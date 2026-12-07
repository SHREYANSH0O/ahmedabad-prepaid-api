from datetime import datetime, date
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

class Circle(Base):
    __tablename__ = "circles"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    region: Mapped[str] = mapped_column(String(80), default="Gujarat")
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class Plan(Base):
    __tablename__ = "plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    price_paise: Mapped[int] = mapped_column(Integer)
    validity_days: Mapped[int] = mapped_column(Integer)
    data_gb: Mapped[float] = mapped_column(Float)
    daily_data_gb: Mapped[float | None] = mapped_column(Float, nullable=True)
    voice_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sms_per_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    circle_id: Mapped[int] = mapped_column(ForeignKey("circles.id"), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    circle = relationship("Circle")

class Subscriber(Base):
    __tablename__ = "subscribers"
    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(String(10), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="user", index=True)
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    circle_id: Mapped[int] = mapped_column(ForeignKey("circles.id"), index=True)
    current_plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id"), nullable=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ported_out_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    circle = relationship("Circle")
    current_plan = relationship("Plan")

class Recharge(Base):
    __tablename__ = "recharges"
    id: Mapped[int] = mapped_column(primary_key=True)
    subscriber_id: Mapped[int] = mapped_column(ForeignKey("subscribers.id"), index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), index=True)
    amount_paise: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="success", index=True)
    transaction_ref: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    subscriber = relationship("Subscriber")
    plan = relationship("Plan")

class Complaint(Base):
    __tablename__ = "complaints"
    __table_args__ = (UniqueConstraint("subscriber_id", "external_ref", name="uq_complaint_source_ref"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    subscriber_id: Mapped[int] = mapped_column(ForeignKey("subscribers.id"), index=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    description: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="app")
    external_ref: Mapped[str] = mapped_column(String(64), index=True)
    dedupe_key: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    subscriber = relationship("Subscriber")

class UsageRecord(Base):
    __tablename__ = "usage_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    subscriber_id: Mapped[int] = mapped_column(ForeignKey("subscribers.id"), index=True)
    usage_date: Mapped[date] = mapped_column(Date, index=True)
    data_mb: Mapped[float] = mapped_column(Float)
    voice_minutes: Mapped[int] = mapped_column(Integer, default=0)
    source_unit: Mapped[str] = mapped_column(String(8), default="MB")
    subscriber = relationship("Subscriber")

class PlanChange(Base):
    __tablename__ = "plan_changes"
    id: Mapped[int] = mapped_column(primary_key=True)
    subscriber_id: Mapped[int] = mapped_column(ForeignKey("subscribers.id"), index=True)
    from_plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id"), nullable=True)
    to_plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"))
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    reason: Mapped[str] = mapped_column(String(120), default="subscriber request")
