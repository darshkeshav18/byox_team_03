"""Idempotent demo account seeder and synthetic statement generator for live teacher demos.

Usage (owner-run from repo root using unpooled Neon URL):
    python -m backend.demo_seed --reset

Never hardcodes real credentials, real bank messages, or database URLs.
Prompts silently for DATABASE_URL_UNPOOLED and demo password when omitted.
"""

from __future__ import annotations

import argparse
import calendar
import getpass
import sys
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy.orm import Session, sessionmaker

from backend.database import create_db_engine, get_direct_database_url, init_db
from backend.models import (
    BudgetThresholdWarning,
    CaptureAlias,
    ChatConsent,
    ChatSearchDocument,
    ChatSearchProgress,
    ChatUsage,
    MerchantPreference,
    SavingsGoal,
    Subscription,
    Transaction,
    User,
    UserPreferences,
    UserProfile,
)
from backend.security import hash_password

IST = timezone(timedelta(hours=5, minutes=30))

DEMO_CAPTURE_PRESETS: tuple[dict, ...] = (
    {
        "id": "hdfc-swiggy-auto",
        "title": "HDFC SMS: Swiggy (Auto Rule)",
        "badge": "Auto 90%",
        "description": "Recognized Food Delivery merchant auto-files into Wants / Food Delivery.",
        "source_type": "sms",
        "sender_or_package": "VK-HDFCBK",
        "raw_text_template": (
            "Rs.345.00 debited from A/c **1234 To Swiggy On {ddmmyy}. Avl Bal Rs.45,155.00 UPI Ref No {ref}"
        ),
        "category": None,
    },
    {
        "id": "supermoney-blinkit-suggested",
        "title": "SuperMoney Notification: BLINKITCOMMERCE (Suggested)",
        "badge": "Suggested 75%",
        "description": "Run-together name stays Uncategorized so Ledger shows Suggested: Groceries.",
        "source_type": "notification",
        "sender_or_package": "money.super.payments",
        "raw_text_template": "Paid ₹615.00 to BLINKITCOMMERCE. UPI Ref No {ref}",
        "category": None,
    },
    {
        "id": "sbi-unknown-campus-cafe",
        "title": "SBI SMS: Campus Cafe (Unknown Merchant)",
        "badge": "Teach Memory",
        "description": "Unknown merchant saves as Uncategorized. Edit it with Remember checked!",
        "source_type": "sms",
        "sender_or_package": "JD-SBIINB",
        "raw_text_template": (
            "Dear UPI user A/C X1234 debited by 245.0 on {ddmmyy} trf to Campus Cafe Refno {ref} "
            "If not done by u call 1800000000"
        ),
        "category": None,
    },
    {
        "id": "sbi-repeat-campus-cafe",
        "title": "SBI SMS: Campus Cafe Repeat (Memory Test)",
        "badge": "Uses Memory",
        "description": "Same merchant with a brand-new Refno — uses your remembered category automatically.",
        "source_type": "sms",
        "sender_or_package": "JD-SBIINB",
        "raw_text_template": (
            "Dear UPI user A/C X1234 debited by 275.0 on {ddmmyy} trf to CAMPUS CAFE Refno {ref} "
            "If not done by u call 1800000000"
        ),
        "category": None,
    },
    {
        "id": "canara-apollo-auto",
        "title": "Canara SMS: Apollo Pharmacy (Auto Medical)",
        "badge": "Auto 90%",
        "description": "Medical merchant auto-files into Needs / Medical.",
        "source_type": "sms",
        "sender_or_package": "CANBNK",
        "raw_text_template": (
            "INR 520.00 DEBITED from A/c XX1234 on {ddmmyy} towards Apollo Pharmacy UPI Ref No {ref}. "
            "Avail.bal INR 44,635.00"
        ),
        "category": None,
    },
    {
        "id": "union-unknown-stationery",
        "title": "Union Bank SMS: Nandi Stationery (Popup Tap)",
        "badge": "Bucket Tap",
        "description": "Simulates tapping 'Needs' on the Android overlay for an unknown local shop.",
        "source_type": "sms",
        "sender_or_package": "UBINBK",
        "raw_text_template": (
            "A/c *1234 Debited for Rs:190.00 on {ddmmyy} Fvg: Nandi Books And Stationery "
            "Avl Bal Rs:44445.00"
        ),
        "category": "Needs",
    },
)


def ist_today(reference: date | None = None) -> date:
    """Return current date in Asia/Kolkata (IST) or explicit reference date."""
    return reference or datetime.now(IST).date()


def _month_offset(day: date, offset: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 + offset, 12)
    return date(year, month + 1, 1)


def _clamped_day(ref: date, desired_day: int) -> date:
    max_day = calendar.monthrange(ref.year, ref.month)[1]
    return ref.replace(day=min(max(1, desired_day), min(max_day, ref.day if desired_day > 20 else max_day)))


def _demo_dates(today: date) -> dict[str, date]:
    """Return consistent synthetic dates anchored within the visible IST month and prior months."""
    max_curr = today.day
    def curr(offset_back: int) -> date:
        d = max(1, max_curr - offset_back)
        return today.replace(day=d)

    prev1 = _month_offset(today, -1)
    prev2 = _month_offset(today, -2)
    return {
        "salary_bonus": curr(min(12, max_curr - 1)),
        "rent": curr(min(11, max_curr - 1)),
        "bigbasket": curr(min(9, max_curr - 1)),
        "blinkit": curr(min(7, max_curr - 1)),
        "kaveri_old": curr(min(6, max_curr - 1)),
        "bescom": curr(min(5, max_curr - 1)),
        "uber": curr(min(4, max_curr - 1)),
        "uber_stmt": curr(min(3, max_curr - 1)) if max_curr >= 4 else curr(min(4, max_curr - 1)) + timedelta(days=1),
        "swiggy": curr(min(3, max_curr - 1)),
        "zomato": curr(min(2, max_curr - 1)),
        "campus_uncat": curr(1 if max_curr >= 2 else 0),
        "example_cafe_1": today,
        "example_cafe_2": curr(1 if max_curr >= 2 else 0),
        "zerodha": curr(min(8, max_curr - 1)),
        "mf_sip": curr(min(6, max_curr - 1)),
        "goal_curr": curr(min(3, max_curr - 1)),
        "cash_ledger_only": curr(1 if max_curr >= 2 else 0),
        "streaming": curr(min(5, max_curr - 1)),
        "medical": curr(min(4, max_curr - 1)),
        "metro_stmt_only": curr(1 if max_curr >= 2 else 0),
        "prev_cafe": prev1.replace(day=min(today.day, calendar.monthrange(prev1.year, prev1.month)[1])),
        "prev_swiggy": prev1.replace(day=min(10, calendar.monthrange(prev1.year, prev1.month)[1])),
        "prev_dmart": prev1.replace(day=min(14, calendar.monthrange(prev1.year, prev1.month)[1])),
        "prev_irctc": prev1.replace(day=min(18, calendar.monthrange(prev1.year, prev1.month)[1])),
        "goal_created": prev2,
        "goal_m2": prev2.replace(day=min(10, calendar.monthrange(prev2.year, prev2.month)[1])),
        "goal_m1": prev1.replace(day=min(10, calendar.monthrange(prev1.year, prev1.month)[1])),
    }


def _epoch_noon_ist(d: date, salt_seconds: int = 0) -> int:
    dt = datetime(d.year, d.month, d.day, 12, 0, 0, tzinfo=IST) + timedelta(seconds=salt_seconds)
    return int(dt.timestamp() * 1000)


def generate_demo_statement_csv(reference: date | None = None) -> str:
    """Build a small synthetic bank CSV aligned with the seeded demo ledger.

    Includes exact matches, a 1-day bank posting gap, one deliberate amount mismatch
    (BESCOM Power Rs. 1,485 vs 1,450), and one statement-only debit (Metro Card Topup).
    """
    today = ist_today(reference)
    dates = _demo_dates(today)

    def fmt(d: date) -> str:
        return d.strftime("%d/%m/%Y")

    rows = [
        "Demo Bank - Account Statement (SYNTHETIC DEMO DATA)",
        "Account Holder,DEMO PRESENTER",
        "Account Number,XXXXXXXX9900",
        f"Statement Period,{fmt(today.replace(day=1))} to {fmt(today)}",
        "",
        "Txn Date,Value Date,Description,Ref No./Cheque No.,Debit,Credit,Balance",
        f"{fmt(dates['salary_bonus'])},{fmt(dates['salary_bonus'])},NEFT CR-DEMO EMPLOYER BONUS,DEMONB2026001,,6500.00,66500.00",
        f"{fmt(dates['bigbasket'])},{fmt(dates['bigbasket'])},UPI/412345678902/BIGBASKET/bigbasket@okbank,412345678902,1850.00,,64650.00",
        f"{fmt(dates['bescom'])},{fmt(dates['bescom'])},UPI/412345678905/BESCOM POWER BILL,412345678905,1485.00,,63165.00",
        f"{fmt(dates['uber_stmt'])},{fmt(dates['uber_stmt'])},UPI/412345678906/UBER INDIA SYSTEMS,412345678906,420.00,,62745.00",
        f"{fmt(dates['swiggy'])},{fmt(dates['swiggy'])},UPI/412345678907/SWIGGY/swiggy@okbank,412345678907,540.00,,62205.00",
        f"{fmt(dates['metro_stmt_only'])},{fmt(dates['metro_stmt_only'])},UPI/412345678999/NAMMA METRO CARD TOPUP,412345678999,250.00,,61955.00",
    ]
    return "\n".join(rows) + "\n"


def reset_and_seed_demo_account(
    db: Session,
    user: User,
    *,
    reset: bool = True,
    reference_date: date | None = None,
) -> dict[str, int]:
    """Seed (or idempotently update / reset) synthetic Workstream B & A data for one User.

    Touches ONLY rows belonging to `user.id`. Zero impact on any other account.
    """
    today = ist_today(reference_date)
    dates = _demo_dates(today)

    if reset:
        db.query(ChatSearchDocument).filter(ChatSearchDocument.user_id == user.id).delete()
        db.query(ChatSearchProgress).filter(ChatSearchProgress.user_id == user.id).delete()
        db.query(ChatConsent).filter(ChatConsent.user_id == user.id).delete()
        db.query(ChatUsage).filter(ChatUsage.user_id == user.id).delete()
        db.query(BudgetThresholdWarning).filter(BudgetThresholdWarning.user_id == user.id).delete()
        db.query(CaptureAlias).filter(CaptureAlias.user_id == user.id).delete()
        db.query(Transaction).filter(Transaction.user_id == user.id).delete()
        db.query(Subscription).filter(Subscription.user_id == user.id).delete()
        db.query(SavingsGoal).filter(SavingsGoal.user_id == user.id).delete()
        db.query(MerchantPreference).filter(MerchantPreference.user_id == user.id).delete()
        db.flush()

    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if profile is None or reset:
        if profile is None:
            profile = UserProfile(user_id=user.id)
            db.add(profile)
        profile.profession = "Salaried"
        profile.income = 60_000.0
        profile.needs_split = 50
        profile.wants_split = 30
        profile.savings_split = 20
        profile.banking_connected = True
        profile.sms_consent = True

    prefs = db.query(UserPreferences).filter(UserPreferences.user_id == user.id).first()
    if prefs is None or reset:
        if prefs is None:
            prefs = UserPreferences(user_id=user.id)
            db.add(prefs)
        prefs.notify_overspend = True
        prefs.notify_renewal = True
        prefs.notify_goals = True
        prefs.phone_number = ""
        prefs.dark_mode = True
        prefs.show_tooltips = False
        prefs.tour_completed = True
        prefs.hide_balance = False
        prefs.last_warned_month = None

    # Pre-seeded merchant preference for Kaveri Dairy -> shows source="history" suggestion
    existing_pref = (
        db.query(MerchantPreference)
        .filter(MerchantPreference.user_id == user.id, MerchantPreference.merchant_key == "kaveri dairy")
        .first()
    )
    if existing_pref is None:
        db.add(
            MerchantPreference(
                user_id=user.id,
                merchant_key="kaveri dairy",
                bucket="Needs",
                category="Groceries",
            )
        )

    existing_tx_ids = {
        row[0] for row in db.query(Transaction.external_id).filter(Transaction.user_id == user.id).all()
    }
    seed_txns = [
        Transaction(
            external_id="dm-bonus1",
            user_id=user.id,
            amount=6500.0,
            txn_type="credit",
            bucket="Savings",
            category="Other Income",
            txn_date=dates["salary_bonus"].isoformat(),
            note="NEFT CR DEMO EMPLOYER BONUS",
            bank="HDFC",
            source_type="sms",
            raw_text="INR 6500.00 credited to A/c **1234 NEFT CR-DEMO EMPLOYER BONUS Ref DEMONB2026001",
            capture_id="demo-cap-bonus1",
            timestamp_ms=_epoch_noon_ist(dates["salary_bonus"], 10),
        ),
        Transaction(
            external_id="dm-rent01",
            user_id=user.id,
            amount=16000.0,
            txn_type="debit",
            bucket="Needs",
            category="Rent",
            txn_date=dates["rent"].isoformat(),
            note="NoBroker Rental",
            bank="HDFC",
            source_type="sms",
            raw_text="Rs.16000.00 debited from A/c **1234 To NoBroker Rental On 02/12/26 UPI Ref No 412345678901.",
            capture_id="demo-cap-rent01",
            timestamp_ms=_epoch_noon_ist(dates["rent"], 20),
        ),
        Transaction(
            external_id="dm-groc01",
            user_id=user.id,
            amount=1850.0,
            txn_type="debit",
            bucket="Needs",
            category="Groceries",
            txn_date=dates["bigbasket"].isoformat(),
            note="BigBasket",
            bank="HDFC",
            source_type="sms",
            raw_text="Rs.1850.00 debited from A/c **1234 To BigBasket On 03/12/26 UPI Ref No 412345678902.",
            capture_id="demo-cap-groc01",
            timestamp_ms=_epoch_noon_ist(dates["bigbasket"], 30),
        ),
        Transaction(
            external_id="dm-blnk01",
            user_id=user.id,
            amount=740.0,
            txn_type="debit",
            bucket="Uncategorized",
            category="Uncategorized",
            txn_date=dates["blinkit"].isoformat(),
            note="BLINKITCOMMERCE",
            bank="SuperMoney",
            source_type="notification",
            raw_text="Paid ₹740.00 to BLINKITCOMMERCE. UPI Ref No 412345678903",
            capture_id="demo-cap-blnk01",
            timestamp_ms=_epoch_noon_ist(dates["blinkit"], 40),
        ),
        Transaction(
            external_id="dm-kav01",
            user_id=user.id,
            amount=320.0,
            txn_type="debit",
            bucket="Uncategorized",
            category="Uncategorized",
            txn_date=dates["kaveri_old"].isoformat(),
            note="Kaveri Dairy",
            bank="Canara",
            source_type="sms",
            raw_text="INR 320.00 DEBITED from A/c XX1234 towards Kaveri Dairy Ref 412345678904.",
            capture_id="demo-cap-kav01",
            timestamp_ms=_epoch_noon_ist(dates["kaveri_old"], 50),
        ),
        Transaction(
            external_id="dm-util01",
            user_id=user.id,
            amount=1450.0,
            txn_type="debit",
            bucket="Needs",
            category="Utilities",
            txn_date=dates["bescom"].isoformat(),
            note="BESCOM Power",
            bank="Canara",
            source_type="sms",
            raw_text="INR 1450.00 DEBITED from A/c XX1234 towards BESCOM Power UPI Ref No 412345678905.",
            capture_id="demo-cap-util01",
            timestamp_ms=_epoch_noon_ist(dates["bescom"], 60),
        ),
        Transaction(
            external_id="dm-trns01",
            user_id=user.id,
            amount=420.0,
            txn_type="debit",
            bucket="Needs",
            category="Transport",
            txn_date=dates["uber"].isoformat(),
            note="Uber India",
            bank="HDFC",
            source_type="sms",
            raw_text="Rs.420.00 debited from A/c **1234 To Uber India On 07/12/26 UPI Ref No 412345678906.",
            capture_id="demo-cap-trns01",
            timestamp_ms=_epoch_noon_ist(dates["uber"], 70),
        ),
        Transaction(
            external_id="dm-med01",
            user_id=user.id,
            amount=480.0,
            txn_type="debit",
            bucket="Needs",
            category="Medical",
            txn_date=dates["medical"].isoformat(),
            note="Tata 1mg",
            bank="HDFC",
            source_type="notification",
            raw_text="Paid Rs.480.00 To Tata 1mg On 07/12/26 UPI Ref No 412345678911.",
            capture_id="demo-cap-med01",
            timestamp_ms=_epoch_noon_ist(dates["medical"], 80),
        ),
        Transaction(
            external_id="dm-food01",
            user_id=user.id,
            amount=540.0,
            txn_type="debit",
            bucket="Wants",
            category="Food Delivery",
            txn_date=dates["swiggy"].isoformat(),
            note="Swiggy",
            bank="HDFC",
            source_type="sms",
            raw_text="Rs.540.00 debited from A/c **1234 To Swiggy On 08/12/26 UPI Ref No 412345678907.",
            capture_id="demo-cap-food01",
            timestamp_ms=_epoch_noon_ist(dates["swiggy"], 90),
        ),
        Transaction(
            external_id="dm-food02",
            user_id=user.id,
            amount=390.0,
            txn_type="debit",
            bucket="Wants",
            category="Food Delivery",
            txn_date=dates["zomato"].isoformat(),
            note="Zomato",
            bank="Canara",
            source_type="sms",
            raw_text="INR 390.00 DEBITED towards Zomato UPI Ref No 412345678908.",
            capture_id="demo-cap-food02",
            timestamp_ms=_epoch_noon_ist(dates["zomato"], 100),
        ),
        Transaction(
            external_id="dm-camp01",
            user_id=user.id,
            amount=260.0,
            txn_type="debit",
            bucket="Uncategorized",
            category="Uncategorized",
            txn_date=dates["campus_uncat"].isoformat(),
            note="Campus Cafe Refno 440011223344",
            bank="SBI",
            source_type="sms",
            raw_text="Dear UPI user A/C X1234 debited by 260.0 on 08/12/26 trf to Campus Cafe Refno 440011223344 If not done by u",
            capture_id="demo-cap-camp01",
            timestamp_ms=_epoch_noon_ist(dates["campus_uncat"], 110),
        ),
        # Chatbot team compatibility rows (Example Cafe exact merchant + Goal Injections + MoM)
        Transaction(
            external_id="dm-cafe1",
            user_id=user.id,
            amount=320.0,
            txn_type="debit",
            bucket="Wants",
            category="Dining Out",
            txn_date=dates["example_cafe_1"].isoformat(),
            note="Merchant: Example Cafe",
            source_type="web",
        ),
        Transaction(
            external_id="dm-cafe2",
            user_id=user.id,
            amount=180.0,
            txn_type="debit",
            bucket="Wants",
            category="Dining Out",
            txn_date=dates["example_cafe_2"].isoformat(),
            note="Merchant: Example Cafe",
            source_type="web",
        ),
        Transaction(
            external_id="dm-sub01",
            user_id=user.id,
            amount=199.0,
            txn_type="debit",
            bucket="Wants",
            category="OTT Subscriptions",
            txn_date=dates["streaming"].isoformat(),
            note="Subscription: Example Streaming",
            is_recurring=True,
            source_type="web",
        ),
        Transaction(
            external_id="dm-stck01",
            user_id=user.id,
            amount=4000.0,
            txn_type="debit",
            bucket="Savings",
            category="Stocks",
            txn_date=dates["zerodha"].isoformat(),
            note="Zerodha Broking",
            bank="HDFC",
            source_type="sms",
            raw_text="Rs.4000.00 debited To Zerodha Broking On 03/12/26 UPI Ref No 412345678912.",
            capture_id="demo-cap-stck01",
            timestamp_ms=_epoch_noon_ist(dates["zerodha"], 120),
        ),
        Transaction(
            external_id="dm-mfinv1",
            user_id=user.id,
            amount=3000.0,
            txn_type="debit",
            bucket="Savings",
            category="Mutual Funds",
            txn_date=dates["mf_sip"].isoformat(),
            note="Nifty 50 Index SIP",
            is_investment=True,
            asset_type="Mutual Funds",
            source_type="web",
        ),
        Transaction(
            external_id="dm-cash01",
            user_id=user.id,
            amount=350.0,
            txn_type="debit",
            bucket="Needs",
            category="Groceries",
            txn_date=dates["cash_ledger_only"].isoformat(),
            note="Local Fruit Market (Cash)",
            source_type="web",
        ),
        Transaction(
            external_id="dm-goal0",
            user_id=user.id,
            amount=2500.0,
            txn_type="debit",
            bucket="Savings",
            category="Emergency Fund",
            txn_date=dates["goal_curr"].isoformat(),
            note="Goal Injection: Emergency Fund",
            source_type="web",
        ),
        # Prior months for Analytics MoM & Chatbot comparison / Goal ETA
        Transaction(
            external_id="dm-pm-c1",
            user_id=user.id,
            amount=300.0,
            txn_type="debit",
            bucket="Wants",
            category="Dining Out",
            txn_date=dates["prev_cafe"].isoformat(),
            note="Merchant: Example Cafe",
            source_type="web",
        ),
        Transaction(
            external_id="dm-pm-sw",
            user_id=user.id,
            amount=410.0,
            txn_type="debit",
            bucket="Wants",
            category="Food Delivery",
            txn_date=dates["prev_swiggy"].isoformat(),
            note="Swiggy",
            source_type="web",
        ),
        Transaction(
            external_id="dm-pm-dm",
            user_id=user.id,
            amount=2100.0,
            txn_type="debit",
            bucket="Needs",
            category="Groceries",
            txn_date=dates["prev_dmart"].isoformat(),
            note="DMart Store",
            source_type="web",
        ),
        Transaction(
            external_id="dm-pm-ir",
            user_id=user.id,
            amount=850.0,
            txn_type="debit",
            bucket="Needs",
            category="Transport",
            txn_date=dates["prev_irctc"].isoformat(),
            note="IRCTC Ticket",
            source_type="web",
        ),
        Transaction(
            external_id="dm-goalm1",
            user_id=user.id,
            amount=5000.0,
            txn_type="debit",
            bucket="Savings",
            category="Emergency Fund",
            txn_date=dates["goal_m1"].isoformat(),
            note="Goal Injection: Emergency Fund",
            source_type="web",
        ),
        Transaction(
            external_id="dm-goalm2",
            user_id=user.id,
            amount=5000.0,
            txn_type="debit",
            bucket="Savings",
            category="Emergency Fund",
            txn_date=dates["goal_m2"].isoformat(),
            note="Goal Injection: Emergency Fund",
            source_type="web",
        ),
    ]

    added_txns = 0
    for txn in seed_txns:
        if txn.external_id not in existing_tx_ids:
            db.add(txn)
            db.flush()
            if txn.capture_id:
                db.add(
                    CaptureAlias(
                        user_id=user.id,
                        capture_id=txn.capture_id,
                        transaction_id=txn.id,
                    )
                )
            added_txns += 1

    existing_sub_ids = {
        row[0] for row in db.query(Subscription.external_id).filter(Subscription.user_id == user.id).all()
    }
    seed_subs = [
        Subscription(
            external_id="dm-sub-s1",
            user_id=user.id,
            name="Example Streaming",
            cost=199.0,
            billing_date=12,
            last_used_date=(today - timedelta(days=45)).isoformat(),
        ),
        Subscription(
            external_id="dm-sub-s2",
            user_id=user.id,
            name="Example Music",
            cost=119.0,
            billing_date=19,
            last_used_date=(today - timedelta(days=1)).isoformat(),
        ),
    ]
    added_subs = 0
    for sub in seed_subs:
        if sub.external_id not in existing_sub_ids:
            db.add(sub)
            added_subs += 1

    existing_goal_ids = {
        row[0] for row in db.query(SavingsGoal.external_id).filter(SavingsGoal.user_id == user.id).all()
    }
    seed_goals = [
        SavingsGoal(
            external_id="dm-goal1",
            user_id=user.id,
            name="Emergency Fund",
            target=30000.0,
            linked_split_percent=50,
            created_date=dates["goal_created"].isoformat(),
        )
    ]
    added_goals = 0
    for g in seed_goals:
        if g.external_id not in existing_goal_ids:
            db.add(g)
            added_goals += 1

    db.commit()
    return {"transactions": added_txns, "subscriptions": added_subs, "goals": added_goals}


def _resolve_unpooled_url(allow_sqlite: bool) -> str:
    raw = get_direct_database_url()
    is_default_sqlite = raw == "sqlite:///./moneywise.db" and not allow_sqlite
    if is_default_sqlite:
        entered = getpass.getpass("Direct database URL (DATABASE_URL_UNPOOLED): ").strip()
        if not entered:
            raise SystemExit("Aborted: DATABASE_URL_UNPOOLED is required unless --allow-sqlite is passed.")
        from backend.database import normalize_database_url

        raw = normalize_database_url(entered)
    if "-pooler." in raw:
        raise SystemExit("Refusing pooled Neon URL: use the direct unpooled connection URL (no '-pooler.').")
    return raw


def _prompt_password() -> str:
    pw1 = getpass.getpass("Demo account password (min 8 chars, hidden): ")
    if len(pw1) < 8:
        raise SystemExit("Password must be at least 8 characters.")
    pw2 = getpass.getpass("Confirm password (hidden): ")
    if pw1 != pw2:
        raise SystemExit("Passwords did not match.")
    return pw1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m backend.demo_seed",
        description="Create or reset one synthetic demo account for classroom presentation.",
    )
    parser.add_argument("--username", help="Demo account username (prompted if omitted)")
    parser.add_argument("--email", default="", help="Optional synthetic email (default generated locally)")
    parser.add_argument("--reset", action="store_true", help="Wipe and re-seed all data for this demo account")
    parser.add_argument("--reset-password", action="store_true", help="Prompt to rotate password for existing demo account")
    parser.add_argument("--no-admin", action="store_true", help="Keep demo account as non-admin (default grants admin for chatbot preview)")
    parser.add_argument("--allow-sqlite", action="store_true", help="Allow seeding default local SQLite DB")
    args = parser.parse_args(argv)

    username = (args.username or input("Demo account username: ")).strip()
    if len(username) < 3:
        print("Error: username must be at least 3 characters.", file=sys.stderr)
        return 1

    direct_url = _resolve_unpooled_url(allow_sqlite=args.allow_sqlite)
    direct_engine = create_db_engine(direct_url, direct=True)
    if direct_url.startswith("sqlite"):
        init_db(target_engine=direct_engine)

    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=direct_engine)
    try:
        with session_factory() as db:
            user = db.query(User).filter(User.username_lower == username.lower()).first()
            if user is None:
                password = _prompt_password()
                email = args.email.strip() or f"{username.lower()}@demo.moneywise.invalid"
                user = User(
                    public_id=uuid4().hex,
                    username=username,
                    username_lower=username.lower(),
                    email=email,
                    password_hash=hash_password(password),
                    is_admin=not args.no_admin,
                )
                db.add(user)
                db.commit()
                db.refresh(user)
                created = True
            else:
                created = False
                if args.reset_password:
                    user.password_hash = hash_password(_prompt_password())
                if not args.no_admin and not user.is_admin:
                    user.is_admin = True
                db.commit()

            counts = reset_and_seed_demo_account(db, user, reset=args.reset or created)
            action = "Created & seeded" if created else ("Reset & re-seeded" if args.reset else "Idempotently ensured")
            print(
                f"{action} synthetic demo account '{user.username}' "
                f"(admin={user.is_admin}, added: {counts['transactions']} txns, "
                f"{counts['subscriptions']} subs, {counts['goals']} goals)."
            )
            return 0
    finally:
        direct_engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
