from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.models import Category

DEFAULT_CATEGORIES = [
    "Food",
    "Transportation",
    "Education",
    "Shopping",
    "Entertainment",
    "Healthcare",
    "Bills",
    "Other",
]


def seed_default_categories(db: Session) -> None:
    existing = set(
        db.scalars(select(Category.name).where(Category.is_default.is_(True))).all()
    )
    missing = [
        Category(name=name, user_id=None, is_default=True)
        for name in DEFAULT_CATEGORIES
        if name not in existing
    ]
    if missing:
        db.add_all(missing)
        db.commit()
