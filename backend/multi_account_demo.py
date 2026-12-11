"""Seed synthetic multi-account demo data (SBI daily spend, Axis CC pay, HDFC Credit Card).

Usage:
    python -m backend.multi_account_demo --port 8766

Also exports `seed_multi_account_demo(db, user, today)` for coordination with
`backend/demo_seed.py` on `demo-production`.
"""

from __future__ import annotations

import argparse
import os
import secrets
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy.orm import Session

from backend.models import Account, Transaction, User, UserPreferences, UserProfile

IST = timezone(timedelta(hours=5, minutes=30))


def seed_multi_account_demo(
    db: Session,
    user: User,
    *,
    reference_date: date | None = None,
) -> dict[str, Account]:
    """Idempotently attach SBI Daily Spend, Axis Bill Pay, and HDFC Credit Card with demo txns."""
    today = reference_date or datetime.now(IST).date()
    as_of = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    def _get_or_create(ext_id: str, **kwargs) -> Account:
        acct = db.query(Account).filter(Account.user_id == user.id, Account.external_id == ext_id).first()
        if acct is None:
            acct = Account(external_id=ext_id, user_id=user.id, **kwargs)
            db.add(acct)
            db.flush()
        return acct

    sbi = _get_or_create(
        "demo-sbi-1234",
        bank="SBI",
        account_type="savings",
        masked_last4="1234",
        nickname="SBI Daily Spend",
        balance=24550.0,
        balance_as_of=as_of,
        include_in_budget=True,
        include_in_balance=True,
        needs_setup=False,
        active=True,
    )
    axis = _get_or_create(
        "demo-axis-5678",
        bank="Axis",
        account_type="savings",
        masked_last4="5678",
        nickname="Axis Bill Pay",
        balance=31800.0,
        balance_as_of=as_of,
        include_in_budget=False,
        include_in_balance=False,
        needs_setup=False,
        active=True,
    )
    hdfc_card = _get_or_create(
        "demo-hdfc-4422",
        bank="HDFC",
        account_type="credit_card",
        masked_last4="4422",
        nickname="HDFC Credit Card",
        balance=None,
        balance_as_of=as_of,
        credit_limit=93800.0,
        include_in_budget=True,
        include_in_balance=False,
        needs_setup=False,
        active=True,
    )

    pair_id = "pair-demo-cc1"
    samples = [
        # Scenario A: SBI daily spend reduces SBI balance & counts once
        Transaction(
            external_id="ma-sbi1",
            user_id=user.id,
            account_id=sbi.id,
            amount=450.0,
            txn_type="debit",
            kind="expense",
            bucket="Needs",
            category="Groceries",
            txn_date=today.isoformat(),
            note="Fresh Mart UPI",
            bank="SBI",
            available_balance=24550.0,
            source_type="sms",
        ),
        # Scenario C: Credit card purchase counts at swipe time
        Transaction(
            external_id="ma-card1",
            user_id=user.id,
            account_id=hdfc_card.id,
            amount=6200.0,
            txn_type="debit",
            kind="expense",
            bucket="Wants",
            category="Shopping",
            txn_date=(today - timedelta(days=2)).isoformat(),
            note="Merchant: Electronics Store (Card 4422)",
            bank="HDFC",
            source_type="sms",
        ),
        # Scenario B & D: Axis CC bill payment + card payment received paired as Transfer
        Transaction(
            external_id="ma-axpay",
            user_id=user.id,
            account_id=axis.id,
            amount=6200.0,
            txn_type="debit",
            kind="transfer",
            bucket="Transfer",
            category="Credit Card Payment",
            txn_date=today.isoformat(),
            note="HDFC Credit Card ending 4422 Bill Payment",
            bank="Axis",
            available_balance=31800.0,
            transfer_pair_id=pair_id,
            source_type="sms",
        ),
        Transaction(
            external_id="ma-ccrec",
            user_id=user.id,
            account_id=hdfc_card.id,
            amount=6200.0,
            txn_type="credit",
            kind="transfer",
            bucket="Transfer",
            category="Credit Card Payment",
            txn_date=today.isoformat(),
            note="Payment received towards HDFC Credit Card 4422",
            bank="HDFC",
            transfer_pair_id=pair_id,
            source_type="sms",
        ),
    ]
    for row in samples:
        exists = db.query(Transaction).filter(Transaction.user_id == user.id, Transaction.external_id == row.external_id).first()
        if exists is None:
            db.add(row)

    db.flush()
    return {"sbi": sbi, "axis": axis, "hdfc_card": hdfc_card}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    frontend = root / "frontend" / "dist"
    with TemporaryDirectory(prefix="moneywise-multi-account-") as directory:
        url = f"sqlite:///{Path(directory, 'multi_demo.db').as_posix()}"
        os.environ.update({
            "APP_ENV": "development",
            "DATABASE_URL": url,
            "DATABASE_URL_UNPOOLED": url,
            "JWT_SECRET_KEY": secrets.token_urlsafe(32),
            "MONEYWISE_FRONTEND_DIST": str(frontend),
        })

        from alembic import command
        from alembic.config import Config
        import uvicorn
        from backend.database import SessionLocal
        from backend.security import hash_password

        cfg = Config(str(root / "alembic.ini"))
        cfg.set_main_option("script_location", str(root / "backend" / "alembic"))
        command.upgrade(cfg, "head")

        with SessionLocal.begin() as db:
            demo_user = User(
                public_id="multi-acct-demo",
                username="multi_demo",
                username_lower="multi_demo",
                email="multi-demo@example.invalid",
                password_hash=hash_password("DemoPass123!"),
            )
            demo_user.profile = UserProfile(income=60000.0, banking_connected=True, sms_consent=True)
            demo_user.preferences = UserPreferences(show_tooltips=False, tour_completed=True)
            db.add(demo_user)
            db.flush()
            seed_multi_account_demo(db, demo_user)

        print("Demo account: multi_demo / DemoPass123!")
        uvicorn.run("backend.main:app", host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
