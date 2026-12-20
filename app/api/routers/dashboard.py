import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_db
from app.api.routers.budgets import compute_budget_status
from app.models.models import Budget, Category, Expense, Income, User
from app.schemas.schemas import (
    CategorySpendingItem,
    DailyExpenseHistoryItem,
    DashboardResponse,
    MonthlySummaryItem,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard & Analytics"])


def _to_money(val) -> Decimal:
    return Decimal(val or 0).quantize(Decimal("0.01"))


@router.get("", response_model=DashboardResponse)
def get_dashboard(
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    start_date: date | None = None,
    end_date: date | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = date.today()
    target_year = year or today.year
    target_month = month or today.month

    month_start = date(target_year, target_month, 1)
    month_end = date(target_year, target_month, calendar.monthrange(target_year, target_month)[1])
    week_start = today - timedelta(days=today.weekday())

    history_end = end_date or today
    history_start = start_date or (history_end - timedelta(days=29))

    total_income = _to_money(
        db.scalar(select(func.coalesce(func.sum(Income.amount), 0)).where(Income.user_id == current_user.id))
    )
    total_expenses = _to_money(
        db.scalar(select(func.coalesce(func.sum(Expense.amount), 0)).where(Expense.user_id == current_user.id))
    )
    current_balance = (total_income - total_expenses).quantize(Decimal("0.01"))

    today_expenses = _to_money(
        db.scalar(
            select(func.coalesce(func.sum(Expense.amount), 0)).where(
                Expense.user_id == current_user.id, Expense.expense_date == today
            )
        )
    )
    weekly_expenses = _to_money(
        db.scalar(
            select(func.coalesce(func.sum(Expense.amount), 0)).where(
                Expense.user_id == current_user.id,
                Expense.expense_date >= week_start,
                Expense.expense_date <= today,
            )
        )
    )
    monthly_expenses = _to_money(
        db.scalar(
            select(func.coalesce(func.sum(Expense.amount), 0)).where(
                Expense.user_id == current_user.id,
                Expense.expense_date >= month_start,
                Expense.expense_date <= month_end,
            )
        )
    )

    cat_rows = db.execute(
        select(Category.id, Category.name, func.coalesce(func.sum(Expense.amount), 0).label("total"))
        .join(Expense, Expense.category_id == Category.id)
        .where(
            Expense.user_id == current_user.id,
            Expense.expense_date >= month_start,
            Expense.expense_date <= month_end,
        )
        .group_by(Category.id, Category.name)
        .order_by(func.sum(Expense.amount).desc())
    ).all()

    category_spending = [
        CategorySpendingItem(
            category_id=row.id,
            category_name=row.name,
            total_amount=_to_money(row.total),
            percentage=round(float((_to_money(row.total) / monthly_expenses) * 100), 2)
            if monthly_expenses > 0
            else 0.0,
        )
        for row in cat_rows
    ]
    highest_category = category_spending[0] if category_spending else None

    year_start = date(target_year, 1, 1)
    year_end = date(target_year, 12, 31)

    income_by_month: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for inc_date, amt in db.execute(
        select(Income.income_date, Income.amount).where(
            Income.user_id == current_user.id,
            Income.income_date >= year_start,
            Income.income_date <= year_end,
        )
    ).all():
        income_by_month[inc_date.month] += Decimal(amt)

    expense_by_month: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for exp_date, amt in db.execute(
        select(Expense.expense_date, Expense.amount).where(
            Expense.user_id == current_user.id,
            Expense.expense_date >= year_start,
            Expense.expense_date <= year_end,
        )
    ).all():
        expense_by_month[exp_date.month] += Decimal(amt)

    monthly_summary = [
        MonthlySummaryItem(
            month=m,
            total_income=_to_money(income_by_month[m]),
            total_expenses=_to_money(expense_by_month[m]),
            net_balance=_to_money(income_by_month[m] - expense_by_month[m]),
        )
        for m in range(1, 13)
    ]

    history_rows = db.execute(
        select(Expense.expense_date, func.coalesce(func.sum(Expense.amount), 0).label("total"))
        .where(
            Expense.user_id == current_user.id,
            Expense.expense_date >= history_start,
            Expense.expense_date <= history_end,
        )
        .group_by(Expense.expense_date)
        .order_by(Expense.expense_date.asc())
    ).all()

    expense_history = [
        DailyExpenseHistoryItem(date=row.expense_date, total_amount=_to_money(row.total))
        for row in history_rows
    ]

    budgets = db.scalars(
        select(Budget)
        .options(joinedload(Budget.category))
        .where(
            Budget.user_id == current_user.id,
            Budget.year == target_year,
            Budget.month == target_month,
        )
    ).all()
    active_alerts = [
        st for b in budgets if (st := compute_budget_status(db, b)).alert_triggered
    ]

    return DashboardResponse(
        total_income=total_income,
        total_expenses=total_expenses,
        current_balance=current_balance,
        today_expenses=today_expenses,
        weekly_expenses=weekly_expenses,
        monthly_expenses=monthly_expenses,
        category_wise_spending=category_spending,
        highest_spending_category=highest_category,
        monthly_summary=monthly_summary,
        expense_history=expense_history,
        active_budget_alerts=active_alerts,
    )
