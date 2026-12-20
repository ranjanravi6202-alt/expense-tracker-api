import calendar
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_db
from app.models.models import Budget, Category, Expense, User
from app.schemas.schemas import (
    BudgetCreate,
    BudgetStatusResponse,
    BudgetUpdate,
    MessageResponse,
)

router = APIRouter(prefix="/budgets", tags=["Budgets"])


def compute_budget_status(db: Session, budget: Budget) -> BudgetStatusResponse:
    last_day = calendar.monthrange(budget.year, budget.month)[1]
    start = date(budget.year, budget.month, 1)
    end = date(budget.year, budget.month, last_day)

    filters = [
        Expense.user_id == budget.user_id,
        Expense.expense_date >= start,
        Expense.expense_date <= end,
    ]
    if budget.category_id is not None:
        filters.append(Expense.category_id == budget.category_id)

    spent = db.scalar(select(func.coalesce(func.sum(Expense.amount), 0)).where(*filters))
    amount_spent = Decimal(spent).quantize(Decimal("0.01"))
    budget_amount = Decimal(budget.amount).quantize(Decimal("0.01"))
    remaining = (budget_amount - amount_spent).quantize(Decimal("0.01"))
    percentage_used = round(float((amount_spent / budget_amount) * 100), 2) if budget_amount > 0 else 0.0

    category_name = budget.category.name if budget.category else "Overall Monthly Budget"
    threshold = float(budget.alert_threshold_percent)

    if percentage_used >= 100.0:
        alert_triggered = True
        alert_level = "exceeded"
        alert_message = f"{category_name} exceeded ({percentage_used}% used)."
    elif percentage_used >= threshold:
        alert_triggered = True
        alert_level = "warning"
        alert_message = f"{category_name} reached {percentage_used}% (threshold: {threshold}%)."
    else:
        alert_triggered = False
        alert_level = "ok"
        alert_message = None

    return BudgetStatusResponse(
        id=budget.id,
        user_id=budget.user_id,
        category_id=budget.category_id,
        category_name=category_name,
        year=budget.year,
        month=budget.month,
        budget_amount=budget_amount,
        amount_spent=amount_spent,
        remaining_budget=remaining,
        percentage_used=percentage_used,
        alert_threshold_percent=budget.alert_threshold_percent,
        alert_triggered=alert_triggered,
        alert_level=alert_level,
        alert_message=alert_message,
    )


@router.post("", response_model=BudgetStatusResponse, status_code=status.HTTP_201_CREATED)
def create_budget(
    payload: BudgetCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    category = None
    if payload.category_id is not None:
        category = db.scalar(
            select(Category).where(
                Category.id == payload.category_id,
                or_(Category.is_default.is_(True), Category.user_id == current_user.id),
            )
        )
        if not category:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    dup_query = select(Budget).where(
        Budget.user_id == current_user.id,
        Budget.year == payload.year,
        Budget.month == payload.month,
        Budget.category_id.is_(None)
        if payload.category_id is None
        else Budget.category_id == payload.category_id,
    )
    if db.scalar(dup_query):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A budget for this period and scope already exists.",
        )

    budget = Budget(
        user_id=current_user.id,
        category_id=payload.category_id,
        year=payload.year,
        month=payload.month,
        amount=payload.amount,
        alert_threshold_percent=payload.alert_threshold_percent,
    )
    db.add(budget)
    db.commit()
    db.refresh(budget)
    budget.category = category
    return compute_budget_status(db, budget)


@router.get("", response_model=list[BudgetStatusResponse])
def list_budgets(
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = date.today()
    target_year = year or today.year
    target_month = month or today.month

    budgets = db.scalars(
        select(Budget)
        .options(joinedload(Budget.category))
        .where(
            Budget.user_id == current_user.id,
            Budget.year == target_year,
            Budget.month == target_month,
        )
        .order_by(Budget.category_id.is_not(None), Budget.id.asc())
    ).all()
    return [compute_budget_status(db, b) for b in budgets]


@router.patch("/{budget_id}", response_model=BudgetStatusResponse)
def update_budget(
    budget_id: int,
    payload: BudgetUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    budget = db.scalar(
        select(Budget)
        .options(joinedload(Budget.category))
        .where(Budget.id == budget_id, Budget.user_id == current_user.id)
    )
    if not budget:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found.")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(budget, field, value)

    db.commit()
    db.refresh(budget)
    return compute_budget_status(db, budget)


@router.delete("/{budget_id}", response_model=MessageResponse)
def delete_budget(
    budget_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    budget = db.scalar(select(Budget).where(Budget.id == budget_id, Budget.user_id == current_user.id))
    if not budget:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found.")

    db.delete(budget)
    db.commit()
    return MessageResponse(message="Budget deleted successfully.")
