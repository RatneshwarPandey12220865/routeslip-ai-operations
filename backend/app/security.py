import hashlib
import hmac
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

from app.config import get_settings

_hasher = PasswordHasher()

# Each role includes everything the previous one can do.
_VIEW = {"runs:read", "workflows:read", "approvals:read", "audit:read", "usage:read", "evals:read"}
_OPERATE = _VIEW | {"runs:start", "runs:control"}
_APPROVE = _OPERATE | {"approvals:decide"}
_ADMIN = _APPROVE | {"workflows:write", "users:read", "users:write", "evals:run"}
PERMISSIONS: dict[str, set[str]] = {
    "viewer": _VIEW,
    "operator": _OPERATE,
    "approver": _APPROVE,
    "admin": _ADMIN,
}


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (Argon2Error, InvalidHashError):
        return False


def issue_token(user_id: str, tenant_id: str) -> str:
    settings = get_settings()
    expires = datetime.now(UTC) + timedelta(hours=settings.session_hours)
    claims = {"sub": user_id, "tenant": tenant_id, "exp": expires}
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def read_token(token: str) -> dict | None:
    try:
        return jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "tenant"]},
        )
    except jwt.InvalidTokenError:
        return None


def sign_webhook(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def verify_webhook(secret: str, body: bytes, signature: str | None) -> bool:
    return hmac.compare_digest(sign_webhook(secret, body), signature or "")
