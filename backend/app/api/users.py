from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import audit
from app.deps import Db, require
from app.models import User
from app.schemas import UserIn, UserOut, UserPatch
from app.security import hash_password

router = APIRouter(prefix="/api/users", tags=["users"])
Admin = Annotated[User, Depends(require("users:write"))]


@router.get("", dependencies=[Depends(require("users:read"))])
def list_users(db: Db) -> list[UserOut]:
    return db.scalars(select(User).order_by(User.name)).all()


@router.post("", status_code=201)
def add_user(body: UserIn, db: Db, admin: Admin) -> UserOut:
    user = User(
        email=body.email.lower(),
        name=body.name,
        role=body.role,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as error:
        raise HTTPException(409, "That email address is already in use") from error
    detail = {"role": user.role}
    audit.record(db, admin.tenant_id, admin.email, "user.added", f"user:{user.email}", detail)
    db.commit()
    return user


@router.patch("/{user_id}")
def change_user(user_id: str, body: UserPatch, db: Db, admin: Admin) -> UserOut:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "No such user")
    if user.id == admin.id:
        raise HTTPException(409, "You cannot change your own access")
    changes = body.model_dump(exclude_none=True)
    for name, value in changes.items():
        setattr(user, name, value)
    audit.record(db, admin.tenant_id, admin.email, "user.changed", f"user:{user.email}", changes)
    db.commit()
    return user
