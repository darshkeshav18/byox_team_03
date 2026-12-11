"""Authenticated PDF & PPTX report endpoints with single-purpose 60s dl_token support."""

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Account, Transaction, User, UserProfile
from backend.routers.user_data import serialize_transaction
from backend.security import create_download_token, get_current_user, get_report_user
from backend.services.reports_pdf import generate_audit_pdf
from backend.services.reports_pptx import generate_audit_pptx

router = APIRouter(prefix="/api/report", tags=["reports"])


class ReportTokenResponse(BaseModel):
    """Short-lived single-purpose download token response."""

    dl_token: str
    expires_in: int = 60


def _load_user_report_context(db: Session, user: User) -> tuple[dict, list[dict]]:
    profile_row = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    txns = db.query(Transaction).filter(Transaction.user_id == user.id).all()
    accts_by_id = {a.id: a for a in db.query(Account).filter(Account.user_id == user.id).all()}

    profile_dict = (
        {
            "profession": profile_row.profession,
            "income": profile_row.income,
            "budgetSplits": {
                "needs": profile_row.needs_split,
                "wants": profile_row.wants_split,
                "savings": profile_row.savings_split,
            },
        }
        if profile_row is not None
        else {"profession": "Salaried", "income": 50000.0, "budgetSplits": {"needs": 50, "wants": 30, "savings": 20}}
    )
    expense_dicts = [serialize_transaction(t, accts_by_id.get(t.account_id)).model_dump() for t in txns]
    return profile_dict, expense_dicts


@router.post("/token", response_model=ReportTokenResponse)
def issue_report_download_token(current_user: User = Depends(get_current_user)) -> ReportTokenResponse:
    """Mint a 60-second single-purpose JWT for browser/Android DownloadManager exports."""
    token = create_download_token(subject=current_user.username_lower, public_id=current_user.public_id)
    return ReportTokenResponse(dl_token=token, expires_in=60)


@router.get("/pdf")
def download_pdf_report(
    reference_date: date | None = None,
    report_user: User = Depends(get_report_user),
    db: Session = Depends(get_db),
) -> Response:
    """Generate and return the authenticated user's multi-page Personal Audit PDF."""
    ref = reference_date or datetime.now(timezone.utc).date()
    profile_dict, expense_dicts = _load_user_report_context(db, report_user)
    pdf_bytes = generate_audit_pdf(
        username=report_user.username,
        profile=profile_dict,
        expenses=expense_dicts,
        reference_date=ref,
    )
    filename = f"MoneyWise_Personal_Audit_{ref.strftime('%Y-%m')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/pptx")
def download_pptx_report(
    reference_date: date | None = None,
    report_user: User = Depends(get_report_user),
    db: Session = Depends(get_db),
) -> Response:
    """Generate and return the authenticated user's 3-slide Monthly Wealth Audit PPTX."""
    ref = reference_date or datetime.now(timezone.utc).date()
    profile_dict, expense_dicts = _load_user_report_context(db, report_user)
    pptx_bytes = generate_audit_pptx(
        username=report_user.username,
        profile=profile_dict,
        expenses=expense_dicts,
        reference_date=ref,
    )
    filename = f"MoneyWise_Audit_{report_user.username_lower}.pptx"
    return Response(
        content=pptx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
