from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import tenant_session
from app.models import User
from app.security import PERMISSIONS, read_token

COOKIE = "routeslip_session"


def _claims(request: Request) -> dict:
    header = request.headers.get("authorization", "")
    token = header.removeprefix("Bearer ") if header else request.cookies.get(COOKIE, "")
    claims = read_token(token)
    if claims is None:
        raise HTTPException(401, "Sign in to continue")
    return claims


def get_db(claims: Annotated[dict, Depends(_claims)]) -> Iterator[Session]:
    with tenant_session(claims["tenant"]) as db:
        yield db


Db = Annotated[Session, Depends(get_db)]


def current_user(db: Db, claims: Annotated[dict, Depends(_claims)]) -> User:
    # Read on every request, so removing a user or changing a role takes effect at once.
    user = db.get(User, claims["sub"])
    if user is None or not user.active:
        raise HTTPException(401, "This account is not active")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require(permission: str):
    def check(user: CurrentUser) -> User:
        if permission not in PERMISSIONS[user.role]:
            raise HTTPException(403, f"Your role ({user.role}) does not allow this")
        return user

    return check
