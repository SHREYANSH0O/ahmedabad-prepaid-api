import json, logging, time
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from app.config import settings
from app.limiting import limiter
from app.database import Base, engine, SessionLocal
from app.models import *
from app.services.data_service import seed
from app.controllers.api import router, initialize_cache

class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({"timestamp":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"level":record.levelname.lower(),"logger":record.name,"message":record.getMessage(), **getattr(record,"extra_fields",{})})

logging.basicConfig(level=logging.INFO)
for handler in logging.getLogger().handlers: handler.setFormatter(JsonFormatter())
log=logging.getLogger("prepaid.api")
app=FastAPI(title=settings.app_name,version="1.0.0",description="Secure prepaid subscriber, plans, recharge, usage, complaints and circles API.",openapi_tags=[{"name":"authentication"},{"name":"circles"},{"name":"plans"},{"name":"subscribers"},{"name":"recharges"},{"name":"complaints"},{"name":"usage"},{"name":"plan changes"}])
app.state.limiter=limiter
app.add_middleware(SlowAPIMiddleware)
app.add_exception_handler(RateLimitExceeded,_rate_limit_exceeded_handler)
app.include_router(router)

@app.middleware("http")
async def security_headers_and_request_log(request:Request,call_next):
    start=time.perf_counter()
    try: response=await call_next(request)
    except Exception:
        log.exception("unhandled_request_error",extra={"extra_fields":{"path":request.url.path,"method":request.method}})
        response=JSONResponse(status_code=500,content={"error":{"code":"internal_error","message":"An unexpected error occurred"}})
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Cache-Control"]="no-store" if request.url.path.startswith(("/subscribers","/recharges","/usage","/complaints")) else response.headers.get("Cache-Control","private, max-age=0")
    response.headers["Referrer-Policy"]="no-referrer"
    log.info("request_complete",extra={"extra_fields":{"method":request.method,"path":request.url.path,"status":response.status_code,"duration_ms":round((time.perf_counter()-start)*1000,2)}})
    return response

@app.exception_handler(RequestValidationError)
async def validation_error(request,exc):
    details=[{"location":e.get("loc"),"message":e.get("msg"),"type":e.get("type")} for e in exc.errors()]
    return JSONResponse(status_code=422,content={"error":{"code":"validation_error","message":"Request validation failed","details":details}})

@app.exception_handler(IntegrityError)
async def integrity_error(request,exc):
    log.warning("integrity_conflict",extra={"extra_fields":{"path":request.url.path}})
    return JSONResponse(status_code=409,content={"error":{"code":"conflict","message":"The request conflicts with an existing record"}})

@app.exception_handler(404)
async def not_found(request,exc):
    detail=getattr(exc,"detail","Not found")
    return JSONResponse(status_code=404,content={"error":{"code":"not_found","message":detail}})

@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    initialize_cache()
    if settings.seed_on_start:
        with SessionLocal() as db: seed(db)

@app.get("/health",tags=["operations"])
def health(): return {"status":"ok"}
