from datetime import datetime, timedelta, timezone
import jwt
from pwdlib import PasswordHash
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import Subscriber

password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

def hash_password(password: str) -> str:
    return password_hash.hash(password)

def verify_password(password: str, hashed: str) -> bool:
    try: return password_hash.verify(password, hashed)
    except Exception: return False

def create_access_token(user: Subscriber) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user.id), "role": user.role, "iat": now,
                       "exp": now + timedelta(minutes=settings.access_token_minutes)},
                      settings.jwt_secret, algorithm=settings.jwt_algorithm)

def current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Subscriber:
    unauthorized = HTTPException(status_code=401, detail="Invalid or expired access token", headers={"WWW-Authenticate":"Bearer"})
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        uid = int(claims["sub"])
    except (jwt.PyJWTError, KeyError, TypeError, ValueError): raise unauthorized
    user = db.get(Subscriber, uid)
    if not user or user.status in {"inactive", "ported_out"}: raise unauthorized
    return user

def require_roles(*roles: str):
    def check(user: Subscriber = Depends(current_user)):
        if user.role not in roles: raise HTTPException(status_code=403, detail="Insufficient role")
        return user
    return check

def owns_or_staff(user: Subscriber, subscriber_id: int):
    if user.role not in {"admin", "staff"} and user.id != subscriber_id:
        raise HTTPException(status_code=404, detail="Resource not found")
