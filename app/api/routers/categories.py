from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.models import Budget, Category, Expense, User
from app.schemas.schemas import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    MessageResponse,
)

router = APIRouter(prefix="/categories", tags=["Categories"])


def _category_name_exists(db: Session, user_id: int, name: str, exclude_id: int | None = None) -> bool:
    query = select(Category).where(
        func.lower(Category.name) == name.strip().lower(),
        or_(Category.is_default.is_(True), Category.user_id == user_id),
    )
    if exclude_id is not None:
        query = query.where(Category.id != exclude_id)
    return db.scalar(query) is not None


@router.get("", response_model=list[CategoryResponse])
def list_categories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Category)
        .where(or_(Category.is_default.is_(True), Category.user_id == current_user.id))
        .order_by(Category.is_default.desc(), Category.name.asc())
    )
    return list(db.scalars(stmt).all())


@router.post("", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clean_name = payload.name.strip()
    if _category_name_exists(db, current_user.id, clean_name):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Category '{clean_name}' already exists.")

    category = Category(name=clean_name, user_id=current_user.id, is_default=False)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.patch("/{category_id}", response_model=CategoryResponse)
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    category = db.get(Category, category_id)
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")
    if category.is_default:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Default categories cannot be modified.")
    if category.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    clean_name = payload.name.strip()
    if _category_name_exists(db, current_user.id, clean_name, exclude_id=category.id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Category '{clean_name}' already exists.")

    category.name = clean_name
    db.commit()
    db.refresh(category)
    return category


@router.delete("/{category_id}", response_model=MessageResponse)
def delete_category(
    category_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    category = db.get(Category, category_id)
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")
    if category.is_default:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Default categories cannot be deleted.")
    if category.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    in_expenses = db.scalar(select(Expense.id).where(Expense.category_id == category.id).limit(1))
    in_budgets = db.scalar(select(Budget.id).where(Budget.category_id == category.id).limit(1))
    if in_expenses or in_budgets:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete category while expenses or budgets reference it.",
        )

    db.delete(category)
    db.commit()
    return MessageResponse(message="Category deleted successfully.")
