from datetime import date
import math
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.models import Income, User
from app.schemas.schemas import (
    IncomeCreate,
    IncomeResponse,
    IncomeUpdate,
    MessageResponse,
    PaginatedResponse,
)

router = APIRouter(prefix="/income", tags=["Income"])


@router.post("", response_model=IncomeResponse, status_code=status.HTTP_201_CREATED)
def create_income(
    payload: IncomeCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    income = Income(
        user_id=current_user.id,
        title=payload.title.strip(),
        amount=payload.amount,
        source=payload.source.strip(),
        income_date=payload.income_date,
        description=payload.description,
    )
    db.add(income)
    db.commit()
    db.refresh(income)
    return income


@router.get("", response_model=PaginatedResponse[IncomeResponse])
def list_income(
    start_date: date | None = None,
    end_date: date | None = None,
    source: str | None = None,
    sort_by: Literal["income_date", "amount", "created_at"] = "income_date",
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filters = [Income.user_id == current_user.id]
    if start_date:
        filters.append(Income.income_date >= start_date)
    if end_date:
        filters.append(Income.income_date <= end_date)
    if source:
        filters.append(Income.source.ilike(f"%{source.strip()}%"))

    base_query = select(Income).where(*filters)
    total = db.scalar(select(func.count()).select_from(base_query.subquery())) or 0
    order_fn = desc if sort_order == "desc" else asc
    items = list(
        db.scalars(
            base_query.order_by(order_fn(getattr(Income, sort_by)), desc(Income.id))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@router.get("/{income_id}", response_model=IncomeResponse)
def get_income(
    income_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    income = db.scalar(select(Income).where(Income.id == income_id, Income.user_id == current_user.id))
    if not income:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Income record not found.")
    return income


@router.patch("/{income_id}", response_model=IncomeResponse)
def update_income(
    income_id: int,
    payload: IncomeUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    income = db.scalar(select(Income).where(Income.id == income_id, Income.user_id == current_user.id))
    if not income:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Income record not found.")

    update_data = payload.model_dump(exclude_unset=True)
    for field in ("title", "source"):
        if field in update_data and update_data[field] is not None:
            update_data[field] = update_data[field].strip()

    for field, value in update_data.items():
        setattr(income, field, value)

    db.commit()
    db.refresh(income)
    return income


@router.delete("/{income_id}", response_model=MessageResponse)
def delete_income(
    income_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    income = db.scalar(select(Income).where(Income.id == income_id, Income.user_id == current_user.id))
    if not income:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Income record not found.")

    db.delete(income)
    db.commit()
    return MessageResponse(message="Income record deleted successfully.")
