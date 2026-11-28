import hashlib
import secrets
from datetime import timedelta
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .db import AuthSession, User, as_utc, utcnow
from .schemas import Credentials, Envelope, UserInfo
from .web import RT, APIError, ok

router = APIRouter(prefix="/auth", tags=["Authentication"])
COOKIE = "legal_lite_session"
passwords = PasswordHasher()
DUMMY_HASH = passwords.hash(secrets.token_urlsafe(24))


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def token(request: Request) -> str | None:
    value = request.cookies.get(COOKIE)
    return digest(value) if value and len(value) == 43 and value.isascii() else None


def current_user(request: Request, runtime: RT) -> User:
    if value := token(request):
        with runtime.db() as db:
            user = db.scalar(select(User).join(AuthSession).where(
                AuthSession.token_hash == value, AuthSession.expires_at > utcnow()))
            if user is not None:
                return user
    raise APIError("AUTH_REQUIRED")


Owner = Annotated[User, Depends(current_user)]


def public(user: User) -> UserInfo:
    return UserInfo(user_id=user.id, email=user.email, created_at=as_utc(user.created_at))


def issue(db, request: Request, response: Response, runtime: RT, user: User):
    if old := token(request):
        db.execute(delete(AuthSession).where(AuthSession.token_hash == old))
    raw = secrets.token_urlsafe(32)
    ttl = timedelta(hours=runtime.settings.session_hours)
    db.add(AuthSession(token_hash=digest(raw), user_id=user.id, expires_at=utcnow() + ttl))
    response.set_cookie(COOKIE, raw, max_age=int(ttl.total_seconds()), httponly=True, samesite="lax",
                        secure=runtime.settings.secure_cookies)


def throttle(request: Request, runtime: RT, action: str, email: str):
    ip = request.client.host if request.client else "unknown"
    runtime.rate.check(action, ip, 20, 600)
    runtime.rate.check(f"{action}-identity", digest(ip + "\0" + email), 8, 600)


@router.post("/register", status_code=201, response_model=Envelope[UserInfo])
def register(data: Credentials, request: Request, response: Response, runtime: RT):
    email = data.email.casefold()
    throttle(request, runtime, "register", email)
    user = User(email=email, password_hash=passwords.hash(data.password))
    try:
        with runtime.lock, runtime.db.begin() as db:
            db.add(user)
            db.flush()
            issue(db, request, response, runtime, user)
    except IntegrityError as exc:
        raise APIError("ACCOUNT_EXISTS") from exc
    return ok(request, public(user))


@router.post("/login", response_model=Envelope[UserInfo])
def login(data: Credentials, request: Request, response: Response, runtime: RT):
    email = data.email.casefold()
    throttle(request, runtime, "login", email)
    with runtime.db() as db:
        user = db.scalar(select(User).where(User.email == email))
    hashed = user.password_hash if user else DUMMY_HASH
    try:
        passwords.verify(hashed, data.password)
    except (VerificationError, InvalidHashError) as exc:
        raise APIError("INVALID_CREDENTIALS") from exc
    if not user:
        raise APIError("INVALID_CREDENTIALS")
    with runtime.lock, runtime.db.begin() as db:
        if passwords.check_needs_rehash(hashed):
            revised = db.get(User, user.id)
            revised.password_hash = passwords.hash(data.password)
        issue(db, request, response, runtime, user)
    return ok(request, public(user))


@router.post("/logout", status_code=204)
def logout(request: Request, runtime: RT):
    if value := token(request):
        with runtime.lock, runtime.db.begin() as db:
            db.execute(delete(AuthSession).where(AuthSession.token_hash == value))
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, httponly=True, samesite="lax", secure=runtime.settings.secure_cookies)
    return response


@router.get("/me", response_model=Envelope[UserInfo])
def me(request: Request, user: Owner):
    return ok(request, public(user))
