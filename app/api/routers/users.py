from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.security import hash_password
from app.models.models import User
from app.schemas.schemas import UserResponse, UserUpdate

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
def get_profile(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserResponse)
def update_profile(
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.email is not None:
        normalized_email = payload.email.lower()
        if normalized_email != current_user.email:
            if db.scalar(select(User).where(User.email == normalized_email)):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already in use.")
            current_user.email = normalized_email

    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.currency is not None:
        current_user.currency = payload.currency.upper()
    if payload.password is not None:
        current_user.hashed_password = hash_password(payload.password)

    db.commit()
    db.refresh(current_user)
    return current_user
