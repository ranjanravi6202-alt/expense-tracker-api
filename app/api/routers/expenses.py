from datetime import date
from decimal import Decimal
import math
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_db
from app.models.models import Category, Expense, PaymentMethod, User
from app.schemas.schemas import (
    ExpenseCreate,
    ExpenseResponse,
    ExpenseUpdate,
    MessageResponse,
    PaginatedResponse,
)

router = APIRouter(prefix="/expenses", tags=["Expenses"])


def _get_accessible_category(db: Session, user_id: int, category_id: int) -> Category:
    category = db.scalar(
        select(Category).where(
            Category.id == category_id,
            or_(Category.is_default.is_(True), Category.user_id == user_id),
        )
    )
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")
    return category


def _serialize_expense(expense: Expense) -> ExpenseResponse:
    return ExpenseResponse(
        id=expense.id,
        user_id=expense.user_id,
        title=expense.title,
        amount=expense.amount,
        category_id=expense.category_id,
        category_name=expense.category.name,
        payment_method=PaymentMethod(expense.payment_method),
        expense_date=expense.expense_date,
        description=expense.description,
        created_at=expense.created_at,
        updated_at=expense.updated_at,
    )


@router.post("", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    category = _get_accessible_category(db, current_user.id, payload.category_id)
    expense = Expense(
        user_id=current_user.id,
        category_id=category.id,
        title=payload.title.strip(),
        amount=payload.amount,
        payment_method=payload.payment_method.value,
        expense_date=payload.expense_date,
        description=payload.description,
    )
    db.add(expense)
    db.commit()
    db.refresh(expense)
    expense.category = category
    return _serialize_expense(expense)


@router.get("", response_model=PaginatedResponse[ExpenseResponse])
def list_expenses(
    start_date: date | None = None,
    end_date: date | None = None,
    category_id: int | None = None,
    category: str | None = None,
    min_amount: Decimal | None = Query(default=None, ge=0),
    max_amount: Decimal | None = Query(default=None, ge=0),
    payment_method: PaymentMethod | None = None,
    search: str | None = None,
    sort_by: Literal["expense_date", "amount", "created_at", "title"] = "expense_date",
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filters = [Expense.user_id == current_user.id]
    if start_date:
        filters.append(Expense.expense_date >= start_date)
    if end_date:
        filters.append(Expense.expense_date <= end_date)
    if category_id:
        filters.append(Expense.category_id == category_id)
    if category:
        filters.append(func.lower(Category.name) == category.strip().lower())
    if min_amount is not None:
        filters.append(Expense.amount >= min_amount)
    if max_amount is not None:
        filters.append(Expense.amount <= max_amount)
    if payment_method:
        filters.append(Expense.payment_method == payment_method.value)
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(or_(Expense.title.ilike(pattern), Expense.description.ilike(pattern)))

    base_query = select(Expense).join(Category, Expense.category_id == Category.id).where(*filters)
    total = db.scalar(select(func.count()).select_from(base_query.subquery())) or 0
    order_fn = desc if sort_order == "desc" else asc

    items_stmt = (
        base_query.options(joinedload(Expense.category))
        .order_by(order_fn(getattr(Expense, sort_by)), desc(Expense.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    expenses = db.scalars(items_stmt).all()
    return PaginatedResponse(
        items=[_serialize_expense(exp) for exp in expenses],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@router.get("/{expense_id}", response_model=ExpenseResponse)
def get_expense(
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    expense = db.scalar(
        select(Expense)
        .options(joinedload(Expense.category))
        .where(Expense.id == expense_id, Expense.user_id == current_user.id)
    )
    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
    return _serialize_expense(expense)


@router.patch("/{expense_id}", response_model=ExpenseResponse)
def update_expense(
    expense_id: int,
    payload: ExpenseUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    expense = db.scalar(
        select(Expense)
        .options(joinedload(Expense.category))
        .where(Expense.id == expense_id, Expense.user_id == current_user.id)
    )
    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")

    update_data = payload.model_dump(exclude_unset=True)
    if "category_id" in update_data:
        _get_accessible_category(db, current_user.id, update_data["category_id"])
    if "payment_method" in update_data and update_data["payment_method"] is not None:
        update_data["payment_method"] = update_data["payment_method"].value
    if "title" in update_data and update_data["title"] is not None:
        update_data["title"] = update_data["title"].strip()

    for field, value in update_data.items():
        setattr(expense, field, value)

    db.commit()
    expense = db.scalar(
        select(Expense).options(joinedload(Expense.category)).where(Expense.id == expense.id)
    )
    return _serialize_expense(expense)


@router.delete("/{expense_id}", response_model=MessageResponse)
def delete_expense(
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    expense = db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.user_id == current_user.id)
    )
    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")

    db.delete(expense)
    db.commit()
    return MessageResponse(message="Expense deleted successfully.")
