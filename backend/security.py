"""Password hashing (Argon2), JWT issuing/verification, and API error helpers."""

from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from backend.database import get_db, get_settings
from backend.models import User

_password_hasher = PasswordHasher()


class ApiError(Exception):
    """Domain HTTP error formatted as {'error': message} to match original API contract."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(message)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2 hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def create_access_token(
    *,
    subject: str,
    public_id: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT containing the user's lowercase username as `sub`."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta if expires_delta is not None else timedelta(minutes=settings.jwt_expire_minutes))
    payload = {
        "sub": subject,
        "uid": public_id,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(401, "Token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise ApiError(401, "Invalid token") from exc


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and return the authenticated User exclusively from the Bearer JWT."""
    if not authorization or not authorization.startswith("Bearer "):
        raise ApiError(401, "Unauthorized access")

    token = authorization[len("Bearer ") :].strip()
    if not token:
        raise ApiError(401, "Unauthorized access")

    payload = decode_access_token(token)
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise ApiError(401, "Invalid token")

    user = db.query(User).filter(User.username_lower == subject.lower().strip()).first()
    if user is None:
        raise ApiError(401, "Invalid token")

    return user
