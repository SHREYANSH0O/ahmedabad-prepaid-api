from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, EmailStr

class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class CircleIn(BaseModel):
    code: str = Field(min_length=2, max_length=10, pattern=r"^[A-Z0-9]+$")
    name: str = Field(min_length=2, max_length=80)
    region: str = Field(default="Gujarat", max_length=80)
    active: bool = True
class CirclePatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    region: str | None = Field(default=None, max_length=80)
    active: bool | None = None
class CircleOut(ORM):
    id: int; code: str; name: str; region: str; active: bool

class PlanIn(BaseModel):
    code: str = Field(min_length=2, max_length=30, pattern=r"^[A-Z0-9-]+$")
    name: str = Field(min_length=2, max_length=120)
    price_paise: int = Field(gt=0, le=10000000)
    validity_days: int = Field(gt=0, le=365)
    data_gb: float = Field(ge=0, le=10000)
    daily_data_gb: float | None = Field(default=None, ge=0, le=100)
    voice_minutes: int | None = Field(default=None, ge=0)
    sms_per_day: int | None = Field(default=None, ge=0)
    circle_id: int = Field(gt=0)
    active: bool = True
    description: str = Field(default="", max_length=1000)
class PlanPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    price_paise: int | None = Field(default=None, gt=0, le=10000000)
    validity_days: int | None = Field(default=None, gt=0, le=365)
    data_gb: float | None = Field(default=None, ge=0, le=10000)
    daily_data_gb: float | None = Field(default=None, ge=0, le=100)
    voice_minutes: int | None = Field(default=None, ge=0)
    sms_per_day: int | None = Field(default=None, ge=0)
    active: bool | None = None
    description: str | None = Field(default=None, max_length=1000)
class PlanOut(ORM):
    id: int; code: str; name: str; price_paise: int; validity_days: int; data_gb: float
    daily_data_gb: float | None; voice_minutes: int | None; sms_per_day: int | None
    circle_id: int; active: bool; description: str

class SubscriberIn(BaseModel):
    phone: str = Field(pattern=r"^[6-9][0-9]{9}$")
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr | None = None
    password: str = Field(min_length=10, max_length=128)
    circle_id: int = Field(gt=0)
    current_plan_id: int | None = Field(default=None, gt=0)
    status: Literal["active", "inactive", "ported_out"] = "active"
class SubscriberPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    circle_id: int | None = Field(default=None, gt=0)
    current_plan_id: int | None = Field(default=None, gt=0)
    status: Literal["active", "inactive", "ported_out"] | None = None
class SubscriberOut(ORM):
    id: int; phone: str; name: str; email: str | None; role: str; status: str; circle_id: int; current_plan_id: int | None
    joined_at: datetime; ported_out_at: datetime | None

class RechargeIn(BaseModel):
    plan_id: int = Field(gt=0)
    transaction_ref: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
class RechargeOut(ORM):
    id: int; subscriber_id: int; plan_id: int; amount_paise: int; status: str; transaction_ref: str; created_at: datetime
class ComplaintIn(BaseModel):
    category: str = Field(min_length=2, max_length=40)
    description: str = Field(min_length=5, max_length=2000)
    source: Literal["app", "call_centre", "web"] = "app"
    external_ref: str = Field(min_length=4, max_length=64)
class ComplaintPatch(BaseModel):
    status: Literal["open", "investigating", "resolved", "closed"]
class ComplaintOut(ORM):
    id: int; subscriber_id: int; category: str; description: str; source: str; external_ref: str; dedupe_key: str; status: str; created_at: datetime
class UsageIn(BaseModel):
    usage_date: date
    data_amount: float = Field(ge=0, le=10_000_000)
    data_unit: Literal["MB", "GB"]
    voice_minutes: int = Field(default=0, ge=0, le=100000)
class UsageOut(ORM):
    id: int; subscriber_id: int; usage_date: date; data_mb: float; voice_minutes: int; source_unit: str
class ChangeIn(BaseModel):
    to_plan_id: int = Field(gt=0)
    reason: str = Field(default="subscriber request", min_length=3, max_length=120)
class ChangeOut(ORM):
    id: int; subscriber_id: int; from_plan_id: int | None; to_plan_id: int; changed_at: datetime; reason: str
class TokenOut(BaseModel):
    access_token: str; token_type: str = "bearer"; expires_in: int
class Page(BaseModel):
    items: list; total: int; limit: int; offset: int
