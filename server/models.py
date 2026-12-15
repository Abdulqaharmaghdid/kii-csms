from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, column, func
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def now() -> datetime:
    return datetime.now()


class User(Base):
    __tablename__ = "users"
    __table_args__ = (Index("ux_users_username_lower", func.lower(column("username")), unique=True),)
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default="user")
    department: Mapped[str] = mapped_column(String(120), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    recovery_question: Mapped[str] = mapped_column(String(250), default="")
    recovery_answer_hash: Mapped[str] = mapped_column(String(200), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    token_version: Mapped[int] = mapped_column(Integer, default=1)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    language: Mapped[str] = mapped_column(String(8), default="en")
    totp_secret: Mapped[str] = mapped_column(String(64), default="")
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    permissions: Mapped[str] = mapped_column(String(500), default="")

    def permission_set(self) -> set[str]:
        return {p.strip() for p in self.permissions.split(",") if p.strip()}

    created_by: Mapped[Optional["User"]] = relationship(remote_side=[id])

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (Index("ux_categories_name_lower", func.lower(column("name")), unique=True),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(String(250), default="")
    color: Mapped[str] = mapped_column(String(10), default="#714B67")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    items: Mapped[list["Item"]] = relationship(back_populates="category")


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("qty >= 0", name="ck_items_qty_nonnegative"),
        CheckConstraint("min_qty >= 0", name="ck_items_min_qty_nonnegative"),
        CheckConstraint("cost_cents >= 0", name="ck_items_cost_cents_nonnegative"),
        Index("ux_items_part_number_lower", func.lower(column("part_number")), unique=True),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    part_number: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    qty: Mapped[int] = mapped_column(Integer, default=0)
    min_qty: Mapped[int] = mapped_column(Integer, default=0)
    unit: Mapped[str] = mapped_column(String(20), default="pcs")
    location: Mapped[str] = mapped_column(String(120), default="")
    supplier: Mapped[str] = mapped_column(String(160), default="")
    cost_cents: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id"), nullable=True)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)

    photo_path: Mapped[str] = mapped_column(String(300), default="")

    @hybrid_property
    def cost(self) -> float:
        return (self.cost_cents or 0) / 100

    @cost.setter
    def cost(self, value) -> None:
        self.cost_cents = int(round(float(value or 0) * 100))

    @cost.expression
    def cost(cls):
        return cls.cost_cents / 100.0

    category: Mapped[Optional[Category]] = relationship(back_populates="items")
    created_by: Mapped[Optional[User]] = relationship()


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("budget_cents >= 0", name="ck_projects_budget_cents_nonnegative"),
        Index("ux_projects_code_upper", func.upper(column("code")), unique=True),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    manager: Mapped[str] = mapped_column(String(120), default="")
    budget_cents: Mapped[int] = mapped_column(Integer, default=0)

    @hybrid_property
    def budget(self) -> float:
        return (self.budget_cents or 0) / 100

    @budget.setter
    def budget(self, value) -> None:
        self.budget_cents = int(round(float(value or 0) * 100))

    @budget.expression
    def budget(cls):
        return cls.budget_cents / 100.0
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class StoreRequest(Base):
    __tablename__ = "requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    approver_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="request", index=True)  # request | return
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(20), default="pc")
    decision_note: Mapped[str] = mapped_column(Text, default="")
    decided_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    requester: Mapped[User] = relationship(foreign_keys=[requester_id])
    approver: Mapped[Optional[User]] = relationship(foreign_keys=[approver_id])
    decided_by: Mapped[Optional[User]] = relationship(foreign_keys=[decided_by_id])
    project: Mapped[Optional[Project]] = relationship()
    lines: Mapped[list["RequestLine"]] = relationship(back_populates="request", cascade="all, delete-orphan")

    @property
    def code(self) -> str:
        prefix = "RET" if self.kind == "return" else "REQ"
        return f"{prefix}-{self.id:05d}"


class RequestLine(Base):
    __tablename__ = "request_lines"
    __table_args__ = (
        CheckConstraint("qty > 0", name="ck_request_lines_qty_positive"),
        CheckConstraint("rating IS NULL OR rating BETWEEN 1 AND 5", name="ck_request_lines_rating_range"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id", ondelete="CASCADE"))
    item_id: Mapped[Optional[int]] = mapped_column(ForeignKey("items.id", ondelete="SET NULL"), nullable=True)
    part_number: Mapped[str] = mapped_column(String(80))
    item_name: Mapped[str] = mapped_column(String(200))
    location: Mapped[str] = mapped_column(String(120), default="")
    qty: Mapped[int] = mapped_column(Integer)
    unit_cost_cents: Mapped[int] = mapped_column(Integer, default=0)

    @hybrid_property
    def unit_cost(self) -> float:
        return (self.unit_cost_cents or 0) / 100

    @unit_cost.setter
    def unit_cost(self, value) -> None:
        self.unit_cost_cents = int(round(float(value or 0) * 100))

    @unit_cost.expression
    def unit_cost(cls):
        return cls.unit_cost_cents / 100.0
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    rating: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    request: Mapped[StoreRequest] = relationship(back_populates="lines")
    item: Mapped[Optional[Item]] = relationship()
    project: Mapped[Optional[Project]] = relationship()


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30), default="info")
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    ref_type: Mapped[str] = mapped_column(String(30), default="")
    ref_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(20), index=True)  # inventory | request | account
    action: Mapped[str] = mapped_column(String(40))
    summary: Mapped[str] = mapped_column(String(300))
    details: Mapped[str] = mapped_column(Text, default="")
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)

    actor: Mapped[Optional[User]] = relationship()


class PasswordReset(Base):
    __tablename__ = "password_resets"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(120))
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    question: Mapped[str] = mapped_column(String(250), default="")
    answer_matches: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    user: Mapped[Optional[User]] = relationship(foreign_keys=[user_id])
    admin: Mapped[User] = relationship(foreign_keys=[admin_id])


class StockCount(Base):
    __tablename__ = "stock_counts"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    system_qty: Mapped[int] = mapped_column(Integer)
    counted_qty: Mapped[int] = mapped_column(Integer)
    difference: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="")
    counted_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    item: Mapped[Item] = relationship()
    counted_by: Mapped[User] = relationship()
