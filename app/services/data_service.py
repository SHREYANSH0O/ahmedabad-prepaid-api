import hashlib
from sqlalchemy import select
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import *
from app.security import hash_password

def unique_or_409(db: Session, model, **kwargs):
    if db.scalar(select(model).filter_by(**kwargs)): raise HTTPException(409, "A record with these unique values already exists")

def seed(db: Session):
    if db.scalar(select(Circle.id).limit(1)): return
    c = Circle(code="GJ", name="Gujarat", region="Ahmedabad and Gujarat")
    db.add(c); db.flush()
    plans = [Plan(code="GJ-199", name="Smart 28", price_paise=19900, validity_days=28, data_gb=28, daily_data_gb=1, voice_minutes=unlimited(), sms_per_day=100, circle_id=c.id, description="Affordable daily data"),
             Plan(code="GJ-299", name="Max 28", price_paise=29900, validity_days=28, data_gb=56, daily_data_gb=2, voice_minutes=unlimited(), sms_per_day=100, circle_id=c.id, description="Popular daily data plan"),
             Plan(code="GJ-499", name="Flex 56", price_paise=49900, validity_days=56, data_gb=100, daily_data_gb=None, voice_minutes=unlimited(), sms_per_day=100, circle_id=c.id, description="Bulk data plan")]
    db.add_all(plans); db.flush()
    people = [Subscriber(phone="9876543210", name="Aarav Shah", email="admin@example.test", password_hash=hash_password("AdminPass!123"), role="admin", circle_id=c.id, current_plan_id=plans[0].id),
              Subscriber(phone="9876543211", name="Meera Patel", email="staff@example.test", password_hash=hash_password("StaffPass!123"), role="staff", circle_id=c.id, current_plan_id=plans[1].id),
              Subscriber(phone="9876543212", name="Kabir Joshi", email="user@example.test", password_hash=hash_password("UserPass!123"), role="user", circle_id=c.id, current_plan_id=plans[0].id),
              Subscriber(phone="9876543213", name="Ported Subscriber", email="ported@example.test", password_hash=hash_password("UserPass!123"), role="user", status="ported_out", circle_id=c.id, current_plan_id=plans[0].id, ported_out_at=__import__('datetime').datetime.utcnow())]
    db.add_all(people); db.flush()
    # Normalize historical mixed-unit usage into MB (1 GB = 1024 MB).
    from datetime import date, timedelta
    db.add_all([UsageRecord(subscriber_id=people[2].id, usage_date=date.today()-timedelta(days=2), data_mb=750, voice_minutes=34, source_unit="MB"),
                UsageRecord(subscriber_id=people[2].id, usage_date=date.today()-timedelta(days=1), data_mb=1536, voice_minutes=51, source_unit="GB")])
    # Same incident arrived via app and call centre; shared dedupe key exposes the duplicate source event.
    digest = hashlib.sha256(b"9876543212|slow-data|market-road-drop").hexdigest()
    db.add_all([Complaint(subscriber_id=people[2].id, category="slow-data", description="Slow data near Market Road", source="app", external_ref="APP-1001", dedupe_key=digest), Complaint(subscriber_id=people[2].id, category="slow-data", description="Slow data near Market Road", source="call_centre", external_ref="CALL-5501", dedupe_key=digest)])
    db.add(Recharge(subscriber_id=people[2].id, plan_id=plans[0].id, amount_paise=19900, transaction_ref="SEED-TXN-1001"))
    # Historical port-out record intentionally had stale active status; reconcile to ported_out.
    db.commit()

def unlimited(): return 999999
