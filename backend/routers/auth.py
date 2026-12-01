"""Authentication routes (/api/auth/register, /api/auth/login)."""

import secrets

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User, UserPreferences
from backend.schemas import AuthResponse, LoginRequest, RegisterRequest
from backend.security import ApiError, create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _generate_short_id() -> str:
    """Generate a compact alphanumeric identifier."""
    return secrets.token_hex(4)


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    """Register a new user with Argon2-hashed password and return a JWT."""
    username = payload.username.strip()
    password = payload.password

    if not username or not password:
        raise ApiError(400, "Username and password are required")

    if len(password) < 8:
        raise ApiError(400, "Password must be at least 8 characters")

    lower_username = username.lower()
    existing = db.query(User).filter(User.username_lower == lower_username).first()
    if existing is not None:
        raise ApiError(400, "Username already registered")

    public_id = _generate_short_id()
    user = User(
        public_id=public_id,
        username=username,
        username_lower=lower_username,
        email=payload.email.strip() if payload.email else "",
        password_hash=hash_password(password),
    )
    db.add(user)
    db.flush()

    prefs = UserPreferences(
        user_id=user.id,
        notify_overspend=True,
        notify_renewal=True,
        notify_goals=True,
        dark_mode=True,
    )
    db.add(prefs)
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.username_lower, public_id=user.public_id)
    return AuthResponse(success=True, username=user.username, access_token=token)


@router.post("/login", response_model=AuthResponse, status_code=status.HTTP_200_OK)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    """Authenticate an existing user and return a signed JWT."""
    username = payload.username.strip()
    password = payload.password

    if not username or not password:
        raise ApiError(400, "Username and password are required")

    lower_username = username.lower()
    user = db.query(User).filter(User.username_lower == lower_username).first()
    if user is None or not verify_password(password, user.password_hash):
        raise ApiError(401, "Invalid username or password")

    token = create_access_token(subject=user.username_lower, public_id=user.public_id)
    return AuthResponse(success=True, username=user.username, access_token=token)
