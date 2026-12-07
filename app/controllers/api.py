from datetime import datetime
import hashlib, json, logging
import time
from threading import Lock
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, or_, func
from sqlalchemy.orm import Session
from redis import Redis
from redis.exceptions import RedisError
from app.config import settings
from app.limiting import limiter
from app.database import get_db
from app.models import *
from app.schemas.api import *
from app.security import current_user, require_roles, verify_password, create_access_token, hash_password, owns_or_staff
from app.services.data_service import unique_or_409

log = logging.getLogger("prepaid.api")
router = APIRouter()
try: cache = Redis.from_url(settings.redis_url, socket_connect_timeout=.15, socket_timeout=.15, decode_responses=True) if settings.cache_enabled else None
except Exception: cache = None
cache_down_until = 0.0
memory_cache: dict[str, tuple[float, str]] = {}
memory_cache_lock = Lock()

def cache_is_available(): return bool(cache) and time.monotonic() >= cache_down_until

def initialize_cache():
    if not cache: return
    try: cache.ping()
    except RedisError: note_cache_failure("startup_ping")

def note_cache_failure(operation: str):
    global cache_down_until
    cache_down_until = time.monotonic() + 15
    log.warning("redis_cache_unavailable", extra={"extra_fields":{"operation":operation,"retry_after_seconds":15}})

def read_plan_cache(key: str):
    if cache_is_available():
        try:
            value=cache.get(key)
            if value: return value
        except RedisError: note_cache_failure("read")
    with memory_cache_lock:
        entry=memory_cache.get(key)
        if entry and entry[0] > time.monotonic(): return entry[1]
        memory_cache.pop(key,None)
    return None

def write_plan_cache(key: str, value: str):
    now=time.monotonic()
    with memory_cache_lock:
        for expired in [k for k,(expires,_) in memory_cache.items() if expires <= now]: memory_cache.pop(expired,None)
        if len(memory_cache) >= 1000 and key not in memory_cache: memory_cache.pop(next(iter(memory_cache)))
        memory_cache[key]=(now+30,value)
    if cache_is_available():
        try: cache.setex(key,30,value)
        except RedisError: note_cache_failure("write")

def ensure(db, model, ident, message="Resource not found"):
    obj = db.get(model, ident)
    if not obj: raise HTTPException(404, message)
    return obj

def page_payload(items, total, limit, offset): return {"items": items, "total": total, "limit": limit, "offset": offset}

def invalidate_plan_cache():
    with memory_cache_lock: memory_cache.clear()
    if not cache_is_available(): return
    try:
        keys=list(cache.scan_iter(match="plans:*",count=100))
        if keys: cache.delete(*keys)
    except RedisError: note_cache_failure("invalidate")

@router.post("/auth/token", response_model=TokenOut, tags=["authentication"])
@limiter.limit(settings.rate_limit)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    u = db.scalar(select(Subscriber).where(or_(Subscriber.phone == form.username, Subscriber.email == form.username)))
    if not u or not verify_password(form.password, u.password_hash) or u.status != "active":
        raise HTTPException(401, "Incorrect credentials or inactive account", headers={"WWW-Authenticate":"Bearer"})
    return {"access_token": create_access_token(u), "expires_in": settings.access_token_minutes * 60}

@router.get("/auth/me", response_model=SubscriberOut, tags=["authentication"])
def me(user=Depends(current_user)): return user

@router.get("/circles", tags=["circles"])
def list_circles(limit: int=Query(50,ge=1,le=100), offset: int=Query(0,ge=0), db: Session=Depends(get_db)):
    rows=db.scalars(select(Circle).order_by(Circle.name).limit(limit).offset(offset)).all(); total=db.scalar(select(func.count(Circle.id)))
    return page_payload(rows,total,limit,offset)
@router.post("/circles", response_model=CircleOut, status_code=201, tags=["circles"])
def create_circle(body: CircleIn, db: Session=Depends(get_db), _=Depends(require_roles("admin"))):
    unique_or_409(db,Circle,code=body.code); unique_or_409(db,Circle,name=body.name)
    row=Circle(**body.model_dump()); db.add(row); db.commit(); db.refresh(row); return row
@router.get("/circles/{circle_id}", response_model=CircleOut, tags=["circles"])
def get_circle(circle_id:int,db:Session=Depends(get_db),_=Depends(current_user)): return ensure(db,Circle,circle_id)
@router.patch("/circles/{circle_id}", response_model=CircleOut, tags=["circles"])
def patch_circle(circle_id:int,body:CirclePatch,db:Session=Depends(get_db),_=Depends(require_roles("admin"))):
    row=ensure(db,Circle,circle_id); [setattr(row,k,v) for k,v in body.model_dump(exclude_unset=True).items()]; db.commit(); db.refresh(row); return row
@router.delete("/circles/{circle_id}",status_code=204,tags=["circles"])
def delete_circle(circle_id:int,db:Session=Depends(get_db),_=Depends(require_roles("admin"))):
    row=ensure(db,Circle,circle_id)
    if db.scalar(select(Plan.id).where(Plan.circle_id==circle_id).limit(1)): raise HTTPException(409,"Circle is referenced by plans")
    db.delete(row); db.commit()

@router.get("/plans",tags=["plans"])
@limiter.limit(settings.rate_limit)
def list_plans(request:Request, q:str|None=None, circle_id:int|None=Query(None,gt=0), min_price_paise:int|None=Query(None,ge=0), max_price_paise:int|None=Query(None,ge=0), min_data_gb:float|None=Query(None,ge=0), active:bool=True, limit:int=Query(50,ge=1,le=100), offset:int=Query(0,ge=0), db:Session=Depends(get_db)):
    if min_price_paise is not None and max_price_paise is not None and min_price_paise > max_price_paise: raise HTTPException(422,"min_price_paise must not exceed max_price_paise")
    key="plans:"+hashlib.sha256(json.dumps([q,circle_id,min_price_paise,max_price_paise,min_data_gb,active,limit,offset]).encode()).hexdigest()
    cached=read_plan_cache(key)
    if cached: return json.loads(cached)
    filters=[Plan.active==active]
    if q: filters.append(or_(Plan.name.ilike(f"%{q}%"),Plan.code.ilike(f"%{q}%")))
    if circle_id: filters.append(Plan.circle_id==circle_id)
    if min_price_paise is not None: filters.append(Plan.price_paise>=min_price_paise)
    if max_price_paise is not None: filters.append(Plan.price_paise<=max_price_paise)
    if min_data_gb is not None: filters.append(Plan.data_gb>=min_data_gb)
    total=db.scalar(select(func.count(Plan.id)).where(*filters)) or 0
    rows=db.scalars(select(Plan).where(*filters).order_by(Plan.price_paise).limit(limit).offset(offset)).all()
    out=page_payload([PlanOut.model_validate(x).model_dump() for x in rows],total,limit,offset)
    write_plan_cache(key,json.dumps(out))
    return out
@router.post("/plans",response_model=PlanOut,status_code=201,tags=["plans"])
def create_plan(body:PlanIn,db:Session=Depends(get_db),_=Depends(require_roles("admin","staff"))):
    ensure(db,Circle,body.circle_id,"Circle not found"); unique_or_409(db,Plan,code=body.code); row=Plan(**body.model_dump()); db.add(row); db.commit(); db.refresh(row)
    invalidate_plan_cache()
    return row
@router.get("/plans/compare",tags=["plans"])
def compare_plans(ids:str=Query(...,description="Comma separated plan IDs; max 10"),db:Session=Depends(get_db),_=Depends(current_user)):
    try: parsed=[int(x) for x in ids.split(",")]
    except ValueError: raise HTTPException(422,"Plan IDs must be integers")
    if not 1<=len(parsed)<=10: raise HTTPException(422,"Provide between 1 and 10 plan IDs")
    rows=db.scalars(select(Plan).where(Plan.id.in_(set(parsed)),Plan.active.is_(True))).all()
    if len(rows)!=len(set(parsed)): raise HTTPException(404,"One or more plans not found")
    return sorted(rows,key=lambda x:x.price_paise)
@router.get("/plans/{plan_id}",response_model=PlanOut,tags=["plans"])
def get_plan(plan_id:int,db:Session=Depends(get_db),_=Depends(current_user)): return ensure(db,Plan,plan_id)
@router.patch("/plans/{plan_id}",response_model=PlanOut,tags=["plans"])
def patch_plan(plan_id:int,body:PlanPatch,db:Session=Depends(get_db),_=Depends(require_roles("admin","staff"))):
    row=ensure(db,Plan,plan_id); [setattr(row,k,v) for k,v in body.model_dump(exclude_unset=True).items()]; db.commit(); db.refresh(row)
    invalidate_plan_cache()
    return row
@router.delete("/plans/{plan_id}",status_code=204,tags=["plans"])
def delete_plan(plan_id:int,db:Session=Depends(get_db),_=Depends(require_roles("admin"))):
    row=ensure(db,Plan,plan_id)
    if db.scalar(select(Subscriber.id).where(Subscriber.current_plan_id==plan_id).limit(1)): raise HTTPException(409,"Plan is assigned to a subscriber")
    row.active=False; db.commit()
    invalidate_plan_cache()

@router.get("/subscribers",tags=["subscribers"])
def list_subscribers(status:str|None=None,q:str|None=None,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),db:Session=Depends(get_db),_=Depends(require_roles("admin","staff"))):
    filters=[]
    if status: filters.append(Subscriber.status==status)
    if q: filters.append(or_(Subscriber.phone.contains(q),Subscriber.name.ilike(f"%{q}%")))
    total=db.scalar(select(func.count(Subscriber.id)).where(*filters)) or 0; rows=db.scalars(select(Subscriber).where(*filters).order_by(Subscriber.id).limit(limit).offset(offset)).all()
    return page_payload(rows,total,limit,offset)
@router.post("/subscribers",response_model=SubscriberOut,status_code=201,tags=["subscribers"])
def create_subscriber(body:SubscriberIn,db:Session=Depends(get_db),_=Depends(require_roles("admin","staff"))):
    ensure(db,Circle,body.circle_id,"Circle not found")
    if body.current_plan_id: ensure(db,Plan,body.current_plan_id,"Plan not found")
    unique_or_409(db,Subscriber,phone=body.phone)
    if body.email: unique_or_409(db,Subscriber,email=str(body.email))
    d=body.model_dump(); d["password_hash"]=hash_password(d.pop("password")); row=Subscriber(**d); db.add(row); db.commit(); db.refresh(row); return row
@router.get("/subscribers/{subscriber_id}",response_model=SubscriberOut,tags=["subscribers"])
def get_subscriber(subscriber_id:int,db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    owns_or_staff(user,subscriber_id); return ensure(db,Subscriber,subscriber_id)
@router.patch("/subscribers/{subscriber_id}",response_model=SubscriberOut,tags=["subscribers"])
def patch_subscriber(subscriber_id:int,body:SubscriberPatch,db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    owns_or_staff(user,subscriber_id); row=ensure(db,Subscriber,subscriber_id)
    if user.role=="user" and body.model_fields_set-{"name","email"}: raise HTTPException(403,"Users may change only their name and email")
    d=body.model_dump(exclude_unset=True)
    if d.get("circle_id"): ensure(db,Circle,d["circle_id"],"Circle not found")
    if d.get("current_plan_id"): ensure(db,Plan,d["current_plan_id"],"Plan not found")
    [setattr(row,k,v) for k,v in d.items()]; db.commit(); db.refresh(row); return row
@router.delete("/subscribers/{subscriber_id}",status_code=204,tags=["subscribers"])
def delete_subscriber(subscriber_id:int,db:Session=Depends(get_db),_=Depends(require_roles("admin"))):
    row=ensure(db,Subscriber,subscriber_id); row.status="inactive"; db.commit()

@router.post("/recharges",response_model=RechargeOut,status_code=201,tags=["recharges"])
def recharge(body:RechargeIn,db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    if user.status!="active": raise HTTPException(403,"Account is not eligible for recharge")
    plan=ensure(db,Plan,body.plan_id,"Plan not found")
    if not plan.active or plan.circle_id!=user.circle_id: raise HTTPException(422,"Plan is inactive or unavailable in subscriber circle")
    unique_or_409(db,Recharge,transaction_ref=body.transaction_ref)
    row=Recharge(subscriber_id=user.id,plan_id=plan.id,amount_paise=plan.price_paise,transaction_ref=body.transaction_ref)
    db.add(row); user.current_plan_id=plan.id; db.commit(); db.refresh(row); return row
@router.get("/recharges",tags=["recharges"])
def list_recharges(subscriber_id:int|None=None,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    if user.role=="user" and subscriber_id not in (None,user.id): raise HTTPException(404,"Resource not found")
    who=subscriber_id if subscriber_id is not None else (None if user.role!="user" else user.id)
    f=[] if who is None else [Recharge.subscriber_id==who]
    total=db.scalar(select(func.count(Recharge.id)).where(*f)) or 0; rows=db.scalars(select(Recharge).where(*f).order_by(Recharge.created_at.desc()).limit(limit).offset(offset)).all(); return page_payload(rows,total,limit,offset)
@router.get("/recharges/{recharge_id}",response_model=RechargeOut,tags=["recharges"])
def get_recharge(recharge_id:int,db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    row=ensure(db,Recharge,recharge_id); owns_or_staff(user,row.subscriber_id); return row

@router.get("/complaints",tags=["complaints"])
def list_complaints(status:str|None=None,subscriber_id:int|None=None,duplicate_only:bool=False,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    if user.role=="user" and subscriber_id not in (None,user.id): raise HTTPException(404,"Resource not found")
    sid=subscriber_id if subscriber_id is not None else (user.id if user.role=="user" else None)
    filters=[]
    if status: filters.append(Complaint.status==status)
    if sid: filters.append(Complaint.subscriber_id==sid)
    if duplicate_only: filters.append(Complaint.dedupe_key.in_(select(Complaint.dedupe_key).group_by(Complaint.dedupe_key).having(func.count(Complaint.id)>1)))
    total=db.scalar(select(func.count(Complaint.id)).where(*filters)) or 0; rows=db.scalars(select(Complaint).where(*filters).order_by(Complaint.created_at.desc()).limit(limit).offset(offset)).all(); return page_payload(rows,total,limit,offset)
@router.post("/complaints",response_model=ComplaintOut,status_code=201,tags=["complaints"])
def create_complaint(body:ComplaintIn,db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    unique_or_409(db,Complaint,subscriber_id=user.id,external_ref=body.external_ref)
    norm=" ".join(body.description.lower().split()); key=hashlib.sha256(f"{user.id}|{body.category.lower()}|{norm}".encode()).hexdigest()
    row=Complaint(subscriber_id=user.id,dedupe_key=key,**body.model_dump()); db.add(row); db.commit(); db.refresh(row); return row
@router.get("/complaints/{complaint_id}",response_model=ComplaintOut,tags=["complaints"])
def get_complaint(complaint_id:int,db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    row=ensure(db,Complaint,complaint_id); owns_or_staff(user,row.subscriber_id); return row
@router.patch("/complaints/{complaint_id}",response_model=ComplaintOut,tags=["complaints"])
def patch_complaint(complaint_id:int,body:ComplaintPatch,db:Session=Depends(get_db),user:Subscriber=Depends(require_roles("admin","staff"))):
    row=ensure(db,Complaint,complaint_id); row.status=body.status; db.commit(); db.refresh(row); return row
@router.delete("/complaints/{complaint_id}",status_code=204,tags=["complaints"])
def delete_complaint(complaint_id:int,db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    row=ensure(db,Complaint,complaint_id); owns_or_staff(user,row.subscriber_id)
    if user.role=="user" and row.status!="open": raise HTTPException(403,"Only open complaints can be deleted")
    db.delete(row); db.commit()

@router.post("/usage",response_model=UsageOut,status_code=201,tags=["usage"])
def add_usage(body:UsageIn,db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    amount=body.data_amount*(1024 if body.data_unit=="GB" else 1)
    row=UsageRecord(subscriber_id=user.id,usage_date=body.usage_date,data_mb=amount,voice_minutes=body.voice_minutes,source_unit=body.data_unit); db.add(row); db.commit(); db.refresh(row); return row
@router.get("/usage",tags=["usage"])
def list_usage(subscriber_id:int|None=None,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    if user.role=="user" and subscriber_id not in (None,user.id): raise HTTPException(404,"Resource not found")
    sid=subscriber_id if subscriber_id is not None else (user.id if user.role=="user" else None); f=[] if sid is None else [UsageRecord.subscriber_id==sid]
    total=db.scalar(select(func.count(UsageRecord.id)).where(*f)) or 0; rows=db.scalars(select(UsageRecord).where(*f).order_by(UsageRecord.usage_date.desc()).limit(limit).offset(offset)).all(); return page_payload(rows,total,limit,offset)

@router.post("/plan-changes",response_model=ChangeOut,status_code=201,tags=["plan changes"])
def create_plan_change(body:ChangeIn,db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    dest=ensure(db,Plan,body.to_plan_id,"Plan not found")
    if not dest.active or dest.circle_id!=user.circle_id: raise HTTPException(422,"Plan unavailable in subscriber circle")
    prev=user.current_plan_id; row=PlanChange(subscriber_id=user.id,from_plan_id=prev,to_plan_id=dest.id,reason=body.reason); user.current_plan_id=dest.id; db.add(row); db.commit(); db.refresh(row); return row
@router.get("/plan-changes",tags=["plan changes"])
def list_plan_changes(subscriber_id:int|None=None,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),db:Session=Depends(get_db),user:Subscriber=Depends(current_user)):
    if user.role=="user" and subscriber_id not in (None,user.id): raise HTTPException(404,"Resource not found")
    sid=subscriber_id if subscriber_id is not None else (user.id if user.role=="user" else None); f=[] if sid is None else [PlanChange.subscriber_id==sid]
    total=db.scalar(select(func.count(PlanChange.id)).where(*f)) or 0; rows=db.scalars(select(PlanChange).where(*f).order_by(PlanChange.changed_at.desc()).limit(limit).offset(offset)).all(); return page_payload(rows,total,limit,offset)
