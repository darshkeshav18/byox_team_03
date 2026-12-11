"""Authenticated & rate-limited bug report feedback routes (/api/feedback/bugs)."""

from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Depends, Header, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import BugReport, User
from backend.security import ApiError, decode_token, get_current_user
from backend.services.rate_limit import check_and_record_bug_report

router = APIRouter(prefix="/api/feedback", tags=["feedback"])

_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _sanitize_text(raw: str, max_len: int) -> str:
    cleaned = _CTRL_RE.sub("", (raw or "")).strip()
    return cleaned[:max_len]


def _resolve_optional_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization[len("Bearer ") :].strip()
    if not token:
        return None
    try:
        payload = decode_token(token, expected_purpose="access")
        sub = payload.get("sub")
        if isinstance(sub, str) and sub.strip():
            return db.query(User).filter(User.username_lower == sub.lower().strip()).first()
    except ApiError:
        return None
    return None


class BugReportCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(min_length=5, max_length=2000)
    severity: Literal["low", "medium", "high"] = "medium"
    pagePath: str = Field(default="/", max_length=120)


class BugReportItem(BaseModel):
    id: int
    reporterUsername: str
    title: str
    description: str
    severity: str
    pagePath: str
    status: str
    createdAt: str


class BugReportCreateResponse(BaseModel):
    success: bool = True
    report: BugReportItem


class BugReportListResponse(BaseModel):
    reports: list[BugReportItem]


def _serialize(row: BugReport) -> BugReportItem:
    return BugReportItem(
        id=row.id,
        reporterUsername=row.reporter_username,
        title=row.title,
        description=row.description,
        severity=row.severity,
        pagePath=row.page_path,
        status=row.status,
        createdAt=row.created_at.isoformat(),
    )


@router.post("/bugs", response_model=BugReportCreateResponse, status_code=status.HTTP_201_CREATED)
def submit_bug_report(
    payload: BugReportCreateRequest,
    request: Request,
    maybe_user: User | None = Depends(_resolve_optional_user),
    db: Session = Depends(get_db),
) -> BugReportCreateResponse:
    """Store a sanitized bug report from a signed-in user or guest session (rate-limited)."""
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"user:{maybe_user.id}" if maybe_user is not None else f"ip:{client_ip}"
    check_and_record_bug_report(rate_key)

    title = _sanitize_text(payload.title, 140)
    description = _sanitize_text(payload.description, 2000)
    page_path = _sanitize_text(payload.pagePath, 120) or "/"
    if len(title) < 3 or len(description) < 5:
        raise ApiError(400, "Please provide a short title and description (at least 5 characters).")

    report = BugReport(
        user_id=maybe_user.id if maybe_user is not None else None,
        reporter_username=maybe_user.username if maybe_user is not None else "guest",
        title=title,
        description=description,
        severity=payload.severity,
        page_path=page_path,
        status="open",
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return BugReportCreateResponse(report=_serialize(report))


@router.get("/bugs", response_model=BugReportListResponse)
def list_bug_reports(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BugReportListResponse:
    """Return the signed-in user's own bug reports, or all reports for admins (IDOR-safe)."""
    query = db.query(BugReport)
    if not current_user.is_admin:
        query = query.filter(BugReport.user_id == current_user.id)
    rows = query.order_by(BugReport.id.desc()).limit(50).all()
    return BugReportListResponse(reports=[_serialize(r) for r in rows])
