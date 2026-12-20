from datetime import date, datetime
from decimal import Decimal
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.models import PaymentMethod

T = TypeVar("T")


class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    currency: str = Field(default="INR", min_length=3, max_length=10)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=10)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserResponse(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    currency: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


class MessageResponse(BaseModel):
    message: str


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class CategoryUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class CategoryResponse(BaseModel):
    id: int
    name: str
    is_default: bool
    user_id: int | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExpenseCreate(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    category_id: int
    payment_method: PaymentMethod = PaymentMethod.OTHER
    expense_date: date
    description: str | None = Field(default=None, max_length=1000)


class ExpenseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=150)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    category_id: int | None = None
    payment_method: PaymentMethod | None = None
    expense_date: date | None = None
    description: str | None = Field(default=None, max_length=1000)


class ExpenseResponse(BaseModel):
    id: int
    user_id: int
    title: str
    amount: Decimal
    category_id: int
    category_name: str
    payment_method: PaymentMethod
    expense_date: date
    description: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class IncomeCreate(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    source: str = Field(min_length=1, max_length=100)
    income_date: date
    description: str | None = Field(default=None, max_length=1000)


class IncomeUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=150)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    source: str | None = Field(default=None, min_length=1, max_length=100)
    income_date: date | None = None
    description: str | None = Field(default=None, max_length=1000)


class IncomeResponse(BaseModel):
    id: int
    user_id: int
    title: str
    amount: Decimal
    source: str
    income_date: date
    description: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BudgetCreate(BaseModel):
    category_id: int | None = None
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    alert_threshold_percent: Decimal = Field(
        default=Decimal("80.00"), gt=0, le=100, max_digits=5, decimal_places=2
    )


class BudgetUpdate(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    alert_threshold_percent: Decimal | None = Field(
        default=None, gt=0, le=100, max_digits=5, decimal_places=2
    )


class BudgetStatusResponse(BaseModel):
    id: int
    user_id: int
    category_id: int | None
    category_name: str
    year: int
    month: int
    budget_amount: Decimal
    amount_spent: Decimal
    remaining_budget: Decimal
    percentage_used: float
    alert_threshold_percent: Decimal
    alert_triggered: bool
    alert_level: str
    alert_message: str | None


class CategorySpendingItem(BaseModel):
    category_id: int
    category_name: str
    total_amount: Decimal
    percentage: float


class MonthlySummaryItem(BaseModel):
    month: int
    total_income: Decimal
    total_expenses: Decimal
    net_balance: Decimal


class DailyExpenseHistoryItem(BaseModel):
    date: date
    total_amount: Decimal


class DashboardResponse(BaseModel):
    total_income: Decimal
    total_expenses: Decimal
    current_balance: Decimal
    today_expenses: Decimal
    weekly_expenses: Decimal
    monthly_expenses: Decimal
    category_wise_spending: list[CategorySpendingItem]
    highest_spending_category: CategorySpendingItem | None
    monthly_summary: list[MonthlySummaryItem]
    expense_history: list[DailyExpenseHistoryItem]
    active_budget_alerts: list[BudgetStatusResponse]
