"""Authentication routes (/api/auth/register, /api/auth/login)."""

import re
import secrets

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User, UserPreferences
from backend.schemas import AuthResponse, LoginRequest, RegisterRequest
from backend.security import ApiError, create_access_token, hash_password, verify_password
from backend.services.rate_limit import (
    check_and_record_register,
    check_login_allowed,
    clear_login_failures,
    record_login_failure,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

_UNSAFE_USERNAME_RE = re.compile(r"[<>&\"'/\\;\x00-\x1f\x7f]")


def _generate_short_id() -> str:
    """Generate a compact alphanumeric identifier."""
    return secrets.token_hex(4)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def _validate_username(raw_username: str) -> str:
    username = (raw_username or "").strip()
    if not username:
        raise ApiError(400, "Username and password are required")
    if len(username) < 2 or len(username) > 48:
        raise ApiError(400, "Username must be between 2 and 48 characters")
    if _UNSAFE_USERNAME_RE.search(username):
        raise ApiError(400, "Username contains unsupported characters")
    return username


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    """Register a new user with Argon2-hashed password and return a JWT."""
    check_and_record_register(_client_ip(request))
    if not payload.username.strip() or not payload.password:
        raise ApiError(400, "Username and password are required")
    username = _validate_username(payload.username)
    password = payload.password

    if len(password) < 8 or len(password) > 128:
        raise ApiError(400, "Password must be between 8 and 128 characters")

    lower_username = username.lower()
    existing = db.query(User).filter(User.username_lower == lower_username).first()
    if existing is not None:
        raise ApiError(400, "Username already registered")

    clean_email = (payload.email or "").strip()[:255]
    if _UNSAFE_USERNAME_RE.search(clean_email.replace("/", "")):
        raise ApiError(400, "Email contains unsupported characters")

    public_id = _generate_short_id()
    user = User(
        public_id=public_id,
        username=username,
        username_lower=lower_username,
        email=clean_email,
        password_hash=hash_password(password),
    )
    db.add(user)
    db.flush()

    prefs = UserPreferences(
        user_id=user.id,
        notify_overspend=True,
        notify_renewal=True,
        notify_goals=True,
        dark_mode=False,
        show_tooltips=False,
    )
    db.add(prefs)
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.username_lower, public_id=user.public_id)
    return AuthResponse(success=True, username=user.username, access_token=token)


@router.post("/login", response_model=AuthResponse, status_code=status.HTTP_200_OK)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    """Authenticate an existing user and return a signed JWT."""
    username = payload.username.strip()
    password = payload.password

    if not username or not password:
        raise ApiError(400, "Username and password are required")

    client_ip = _client_ip(request)
    lower_username = username.lower()
    check_login_allowed(client_ip, lower_username)

    user = db.query(User).filter(User.username_lower == lower_username).first()
    if user is None or not verify_password(password, user.password_hash):
        record_login_failure(client_ip, lower_username)
        raise ApiError(401, "Invalid username or password")

    clear_login_failures(client_ip, lower_username)
    token = create_access_token(subject=user.username_lower, public_id=user.public_id)
    return AuthResponse(success=True, username=user.username, access_token=token)
