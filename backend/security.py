"""Password hashing (Argon2), single-purpose JWT issuing/verification, and admin guards."""

from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, Header, Query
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
    """Create a signed login JWT with `purpose='access'`."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta if expires_delta is not None else timedelta(minutes=settings.jwt_expire_minutes))
    payload = {
        "sub": subject,
        "uid": public_id,
        "purpose": "access",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_download_token(
    *,
    subject: str,
    public_id: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a short-lived (60s) single-purpose JWT for PDF/PPTX report downloads."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta if expires_delta is not None else timedelta(seconds=60))
    payload = {
        "sub": subject,
        "uid": public_id,
        "purpose": "report_download",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str, *, expected_purpose: str) -> dict:
    """Decode and validate a JWT and enforce its single-purpose claim."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(401, "Token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise ApiError(401, "Invalid token") from exc

    if payload.get("purpose") != expected_purpose:
        raise ApiError(401, "Invalid token purpose")

    return payload


def _resolve_user_from_payload(payload: dict, db: Session) -> User:
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise ApiError(401, "Invalid token")

    user = db.query(User).filter(User.username_lower == subject.lower().strip()).first()
    if user is None:
        raise ApiError(401, "Invalid token")
    return user


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    """Resolve authenticated User strictly from an `access` Bearer JWT."""
    if not authorization or not authorization.startswith("Bearer "):
        raise ApiError(401, "Unauthorized access")

    token = authorization[len("Bearer ") :].strip()
    if not token:
        raise ApiError(401, "Unauthorized access")

    payload = decode_token(token, expected_purpose="access")
    return _resolve_user_from_payload(payload, db)


def get_report_user(
    dl_token: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate report download via ?dl_token= (purpose=report_download) OR Bearer access JWT."""
    if dl_token is not None and dl_token.strip():
        payload = decode_token(dl_token.strip(), expected_purpose="report_download")
        return _resolve_user_from_payload(payload, db)

    if authorization and authorization.startswith("Bearer "):
        token = authorization[len("Bearer ") :].strip()
        if token:
            payload = decode_token(token, expected_purpose="access")
            return _resolve_user_from_payload(payload, db)

    raise ApiError(401, "Unauthorized access")


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Enforce admin privilege by checking DB `is_admin` on every request."""
    if not current_user.is_admin:
        raise ApiError(403, "Admin access required")
    return current_user
