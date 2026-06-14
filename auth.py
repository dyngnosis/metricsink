import os
from datetime import datetime, timedelta
from fastapi import Request, HTTPException
from fastapi.responses import RedirectResponse
from passlib.context import CryptContext
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from sqlalchemy.orm import Session
from models import User

SECRET_KEY = os.environ.get("SECRET_KEY", "metricsink-dev-secret-key-change-in-production")
COOKIE_NAME = "metricsink_session"
SESSION_MAX_AGE = 86400  # 24 hours

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
serializer = URLSafeTimedSerializer(SECRET_KEY)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_session_cookie(user_id: int) -> str:
    return serializer.dumps({"user_id": user_id})


def decode_session_cookie(token: str):
    try:
        data = serializer.loads(token, max_age=SESSION_MAX_AGE)
        return data.get("user_id")
    except (BadSignature, SignatureExpired):
        return None


def get_current_user(request: Request, db: Session) -> User | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    user_id = decode_session_cookie(token)
    if not user_id:
        return None
    user = db.query(User).filter(User.id == user_id).first()
    return user


def require_user(request: Request, db: Session) -> User:
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=302, headers={"Location": "/login"})
    return user


def require_admin(request: Request, db: Session) -> User:
    user = require_user(request, db)
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def get_user_by_api_key(api_key: str, db: Session) -> User | None:
    if not api_key:
        return None
    return db.query(User).filter(User.api_key == api_key).first()
