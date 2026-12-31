import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import func, select

from app.config import get_settings
from app.db import system_session
from app.deps import COOKIE, CurrentUser
from app.models import Tenant, User
from app.schemas import LoginIn, MeOut
from app.security import PERMISSIONS, hash_password, issue_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

MAX_FAILURES, WINDOW_SECONDS = 8, 300
_failures: dict[str, deque[float]] = defaultdict(deque)
_lock = Lock()
_UNKNOWN_USER_HASH = hash_password("no such user")


def _blocked(email: str) -> bool:
    with _lock:
        recent = _failures[email]
        while recent and recent[0] < time.monotonic() - WINDOW_SECONDS:
            recent.popleft()
        return len(recent) >= MAX_FAILURES


def _me(user: User) -> MeOut:
    with system_session() as db:
        tenant = db.get(Tenant, user.tenant_id)
    return MeOut(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        tenant=tenant.name,
        permissions=sorted(PERMISSIONS[user.role]),
    )


@router.post("/login")
def login(body: LoginIn, response: Response) -> MeOut:
    email = body.email.lower()
    if _blocked(email):
        raise HTTPException(429, "Too many failed attempts. Try again in five minutes")
    with system_session() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
    # Always hash, so the response time does not reveal whether the address exists.
    valid = verify_password(body.password, user.password_hash if user else _UNKNOWN_USER_HASH)
    if not user or not valid or not user.active:
        with _lock:
            _failures[email].append(time.monotonic())
        raise HTTPException(401, "The email or password is wrong")
    with _lock:
        _failures.pop(email, None)
    settings = get_settings()
    response.set_cookie(
        COOKIE,
        issue_token(user.id, user.tenant_id),
        max_age=settings.session_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.environment == "production",
    )
    return _me(user)


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE)


@router.get("/me")
def me(user: CurrentUser) -> MeOut:
    return _me(user)
