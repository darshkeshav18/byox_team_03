"""Gated live demo routes for Workstream B classroom presentations.

Every endpoint here is strictly inaccessible to guests (401) and non-allowlisted
or non-demo users (403) enforced server-side via `is_demo_user()`.
"""

from __future__ import annotations

import secrets
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import get_db, get_settings
from backend.demo_seed import (
    DEMO_CAPTURE_PRESETS,
    IST,
    generate_demo_statement_csv,
    ist_today,
    reset_and_seed_demo_account,
)
from backend.models import User
from backend.security import ApiError, get_current_user
from backend.services.demo_access import is_demo_user

router = APIRouter(prefix="/api/demo", tags=["demo"])


def require_demo_user(current_user: User = Depends(get_current_user)) -> User:
    """Allow access only when DEMO_MODE_ENABLED=true and username is allowlisted."""
    if not is_demo_user(current_user, get_settings()):
        raise ApiError(403, "Demo mode is not enabled for this account")
    return current_user


class DemoPresetSchema(BaseModel):
    id: str
    title: str
    badge: str
    description: str
    source_type: str
    sender_or_package: str
    raw_text: str
    category: str | None = None


class DemoPresetsResponse(BaseModel):
    presets: list[DemoPresetSchema]
    timezoneLabel: str = "Asia/Kolkata (IST)"


class DemoStatementSampleResponse(BaseModel):
    filename: str
    csvText: str


class DemoResetResponse(BaseModel):
    reset: bool = True
    transactions: int
    subscriptions: int
    goals: int


@router.get("/presets", response_model=DemoPresetsResponse)
def get_demo_presets(
    _demo_user: User = Depends(require_demo_user),
) -> DemoPresetsResponse:
    """Return synthetic SMS/notification presets ready to post to POST /api/ingest."""
    today = ist_today()
    ddmmyy = today.strftime("%d/%m/%y")
    presets: list[DemoPresetSchema] = []
    for idx, item in enumerate(DEMO_CAPTURE_PRESETS, start=1):
        # Generate a fresh 12-digit synthetic UPI reference number per fetch so repeats
        # prove merchant memory handles varying bank reference numbers cleanly.
        ref_digits = f"{datetime.now(IST).strftime('%H%M%S')}{idx:02d}{secrets.randbelow(9000) + 1000}"
        raw_text = item["raw_text_template"].format(ddmmyy=ddmmyy, ref=ref_digits)
        presets.append(
            DemoPresetSchema(
                id=item["id"],
                title=item["title"],
                badge=item["badge"],
                description=item["description"],
                source_type=item["source_type"],
                sender_or_package=item["sender_or_package"],
                raw_text=raw_text,
                category=item["category"],
            )
        )
    return DemoPresetsResponse(presets=presets)


@router.get("/statement-sample", response_model=DemoStatementSampleResponse)
def get_demo_statement_sample(
    _demo_user: User = Depends(require_demo_user),
) -> DemoStatementSampleResponse:
    """Return a synthetic bank statement CSV aligned with the seeded demo dataset."""
    return DemoStatementSampleResponse(
        filename="demo_statement.csv",
        csvText=generate_demo_statement_csv(),
    )


@router.post("/reset", response_model=DemoResetResponse)
def reset_demo_account_data(
    demo_user: User = Depends(require_demo_user),
    db: Session = Depends(get_db),
) -> DemoResetResponse:
    """Reset and re-seed ONLY this allowlisted demo user's dataset."""
    counts = reset_and_seed_demo_account(db, demo_user, reset=True)
    return DemoResetResponse(
        reset=True,
        transactions=counts["transactions"],
        subscriptions=counts["subscriptions"],
        goals=counts["goals"],
    )
