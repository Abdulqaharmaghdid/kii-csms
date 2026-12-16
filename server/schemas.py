from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

PART_NUMBER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._/ -]{0,79}$"
PROJECT_CODE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,59}$"
USERNAME_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
PASSWORD_MAX = 72  # bcrypt uses at most 72 bytes; rejecting longer input avoids ambiguous passwords


def _strong_password(value: str | None) -> str | None:
    if value is None:
        return value
    if len(value.encode()) > PASSWORD_MAX:
        raise ValueError("Password must be at most 72 bytes")
    if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
        raise ValueError("Password must contain at least one letter and one number")
    return value


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=PASSWORD_MAX)
    otp: str = Field(default="", max_length=12)
    device: Literal["pc", "mobile"] = "pc"


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    username: str = Field(min_length=3, max_length=120, pattern=USERNAME_PATTERN)
    password: str = Field(min_length=8, max_length=PASSWORD_MAX)

    _password_strength = field_validator("password")(_strong_password)
    department: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=40)
    recovery_question: str = Field(default="", max_length=250)
    recovery_answer: str = Field(default="", max_length=120)


class ForgotIn(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    recovery_question: str = Field(default="", max_length=250)
    recovery_answer: str = Field(default="", max_length=120)
    admin_id: int = Field(gt=0)
    note: str = Field(default="", max_length=500)


class ProfileIn(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    department: Optional[str] = Field(default=None, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=40)
    language: Optional[Literal["en", "ckb", "ar"]] = None


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=PASSWORD_MAX)
    new_password: str = Field(min_length=8, max_length=PASSWORD_MAX)

    _password_strength = field_validator("new_password")(_strong_password)


class RecoveryIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=PASSWORD_MAX)
    recovery_question: str = Field(min_length=1, max_length=250)
    recovery_answer: str = Field(min_length=1, max_length=120)


class UserCreateIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    username: str = Field(min_length=3, max_length=120, pattern=USERNAME_PATTERN)
    password: str = Field(min_length=8, max_length=PASSWORD_MAX)

    _password_strength = field_validator("password")(_strong_password)
    role: Literal["user", "admin"] = "user"
    department: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=40)
    recovery_question: str = Field(default="", max_length=250)
    recovery_answer: str = Field(default="", max_length=120)
    permissions: list[Literal["inventory", "projects", "approvals", "accounts", "history"]] = []


class UserUpdateIn(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    role: Optional[Literal["user", "admin"]] = None
    department: Optional[str] = Field(default=None, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=40)
    is_active: Optional[bool] = None
    new_password: Optional[str] = Field(default=None, min_length=8, max_length=PASSWORD_MAX)
    permissions: Optional[list[Literal["inventory", "projects", "approvals", "accounts", "history"]]] = None

    _password_strength = field_validator("new_password")(_strong_password)


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=250)
    color: str = Field(default="#0044D8", pattern=r"^#[0-9A-Fa-f]{6}$")


class ItemIn(BaseModel):
    part_number: str = Field(min_length=1, max_length=80, pattern=PART_NUMBER_PATTERN)
    name: str = Field(min_length=1, max_length=200)
    qty: int = Field(ge=0, le=1_000_000)
    min_qty: int = Field(default=0, ge=0, le=1_000_000)
    unit: str = Field(default="pcs", max_length=20)
    location: str = Field(default="", max_length=120)
    supplier: str = Field(default="", max_length=160)
    cost: float = Field(default=0.0, ge=0, le=100_000_000)
    notes: str = Field(default="", max_length=5000)
    category_id: Optional[int] = Field(default=None, gt=0)
    category_name: Optional[str] = Field(default=None, max_length=120)


class ItemUpdateIn(BaseModel):
    part_number: Optional[str] = Field(default=None, min_length=1, max_length=80, pattern=PART_NUMBER_PATTERN)
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    qty: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    min_qty: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    unit: Optional[str] = Field(default=None, max_length=20)
    location: Optional[str] = Field(default=None, max_length=120)
    supplier: Optional[str] = Field(default=None, max_length=160)
    cost: Optional[float] = Field(default=None, ge=0, le=100_000_000)
    notes: Optional[str] = Field(default=None, max_length=5000)
    category_id: Optional[int] = Field(default=None, gt=0)


class ProjectIn(BaseModel):
    code: str = Field(min_length=1, max_length=60, pattern=PROJECT_CODE_PATTERN)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    manager: str = Field(default="", max_length=120)
    budget: float = Field(default=0.0, ge=0, le=1_000_000_000)
    status: Literal["active", "on hold", "closed"] = "active"


class RequestLineIn(BaseModel):
    item_id: int = Field(gt=0)
    qty: int = Field(gt=0, le=1_000_000)
    project_code: Optional[str] = Field(default=None, max_length=200)
    rating: Optional[int] = Field(default=None, ge=1, le=5)


class RequestIn(BaseModel):
    approver_id: Optional[int] = Field(default=None, gt=0)
    project_id: Optional[int] = Field(default=None, gt=0)
    project_code: Optional[str] = Field(default=None, max_length=200)
    note: str = Field(default="", max_length=1000)
    source: Literal["pc", "mobile"] = "pc"
    kind: Literal["request", "return"] = "request"
    lines: list[RequestLineIn] = Field(min_length=1, max_length=100)


class DecisionIn(BaseModel):
    note: str = Field(default="", max_length=1000)


class ResetResolveIn(BaseModel):
    new_password: str = Field(min_length=8, max_length=PASSWORD_MAX)

    _password_strength = field_validator("new_password")(_strong_password)


class TotpEnableIn(BaseModel):
    code: str = Field(min_length=6, max_length=12)


class TotpDisableIn(BaseModel):
    password: str = Field(min_length=1, max_length=PASSWORD_MAX)
    code: str = Field(min_length=6, max_length=12)


class StockCountLineIn(BaseModel):
    item_id: int = Field(gt=0)
    counted_qty: int = Field(ge=0, le=1_000_000)
    note: str = Field(default="", max_length=500)


class StockCountIn(BaseModel):
    lines: list[StockCountLineIn] = Field(min_length=1, max_length=500)
    adjust: bool = False
