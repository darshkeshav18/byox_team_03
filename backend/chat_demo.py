"""Run a private, disposable MoneyWise chatbot demo on this machine."""

import argparse
import os
from datetime import datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory


def _browser_expenses(today):
    """Two months of varied synthetic spending with ordinary merchant labels."""
    merchants = (
        ("Coffee Shop", "Wants", "Dining Out", 145),
        ("Taxi", "Needs", "Transport", 320),
        ("Grocery Store", "Needs", "Groceries", 1_080),
        ("Pharmacy", "Needs", "Medical", 475),
        ("Bookshop", "Wants", "Shopping", 640),
        ("Bakery", "Wants", "Dining Out", 235),
        ("Electricity", "Needs", "Utilities", 1_280),
        ("Food Delivery", "Wants", "Food Delivery", 460),
        ("Bus Pass", "Needs", "Transport", 550),
        ("Cinema", "Wants", "Entertainment", 380),
    )
    for index, days_ago in enumerate(range(1, 61)):
        merchant, bucket, category, base = merchants[(index + index // 10) % len(merchants)]
        amount = base + (index * 37 % 185)
        yield {
            "external_id": f"demo-history-{index}", "amount": amount, "txn_type": "debit",
            "bucket": bucket, "category": category, "txn_date": (today - timedelta(days=days_ago)).isoformat(),
            "note": f"Merchant: {merchant}", "source_type": "web",
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    hosted = parser.add_mutually_exclusive_group()
    hosted.add_argument("--evaluate-gemini", action="store_true", help="Run a live evaluation on disposable synthetic data.")
    hosted.add_argument("--evaluate-sql", action="store_true", help="Run the live SQL smoke test on disposable synthetic data.")
    hosted.add_argument("--gemini-browser", action="store_true", help="Enable Gemini for the seeded synthetic browser account.")
    hosted.add_argument("--hybrid-browser", action="store_true", help="Run the Ollama/Groq browser demo with synthetic data.")
    hosted.add_argument("--evaluate-hybrid", choices=("ollama", "groq"), help="Run the same synthetic cases on one live provider.")
    parser.add_argument("--understanding-demo", action="store_true",
                        help="Seed extra synthetic expenses and enable local category editing.")
    parser.add_argument("--sql-start-at", type=int, default=1, help="Resume the SQL smoke test at a printed case number.")
    args = parser.parse_args()
    hybrid = bool(args.hybrid_browser or args.evaluate_hybrid)
    evaluation = args.evaluate_gemini or args.evaluate_sql or args.evaluate_hybrid
    if args.understanding_demo and (evaluation or args.gemini_browser or hybrid):
        parser.error("The understanding demo runs locally without Gemini.")
    enable_gemini = args.evaluate_gemini or args.evaluate_sql or args.gemini_browser
    demo_key = os.environ.get("GEMINI_API_KEY", "") if enable_gemini else ""
    if enable_gemini and not demo_key:
        parser.error("Set GEMINI_API_KEY in the shell for the synthetic evaluation.")
    groq_key = os.environ.get("GROQ_API_KEY", "") if hybrid and args.evaluate_hybrid != "ollama" else ""
    if args.evaluate_hybrid == "groq" and not groq_key:
        parser.error("Set GROQ_API_KEY in the shell for the synthetic evaluation.")
    root = Path(__file__).resolve().parent.parent
    frontend = root / "frontend" / "dist"
    if not evaluation and not (frontend / "index.html").is_file():
        parser.exit(1, "Build the frontend first with npm --prefix frontend run build.\n")

    with TemporaryDirectory(prefix="moneywise-chat-demo-") as directory:
        url = f"sqlite:///{Path(directory, 'demo.db').as_posix()}"
        os.environ.update({
            "APP_ENV": "development",
            "DATABASE_URL": url,
            "DATABASE_URL_UNPOOLED": url,
            "JWT_SECRET_KEY": token_urlsafe(48),
            "ADMIN_USERNAMES": "",
            "CORS_ORIGINS": "",
            "LLM_PROVIDER": "hybrid" if hybrid else "gemini_free",
            "CHAT_PUBLIC_ENABLED": "false",
            "GEMINI_API_KEY": demo_key,
            "CHAT_TEXT_ALLOWLIST": "moneywise_demo" if demo_key or hybrid else "",
            "CHAT_DAILY_GLOBAL_LIMIT": "10",
            "CHAT_MINUTE_USER_LIMIT": "30",
            "GEMINI_FREE_TIER_CONFIRMED": "true" if demo_key else "false",
            "GEMINI_PAID_SERVICE_CONFIRMED": "false",
            "EMBEDDINGS_ENABLED": "false",
            "MONEYWISE_FRONTEND_DIST": str(frontend),
            "VERCEL": "",
            "VERCEL_ENV": "",
        })

        if args.understanding_demo:
            os.environ["CHAT_EDIT_ENABLED"] = "true"
        if evaluation:
            os.environ.setdefault("GEMINI_CHAT_MODEL", "gemini-3.5-flash-lite")
            os.environ["CHAT_SKILLS_ENABLED"] = "true"
            os.environ["CHAT_SQL_ENABLED"] = "true" if args.evaluate_sql else "false"
        if hybrid:
            os.environ.update({
                "CHAT_SQL_ENABLED": "true", "CHAT_SKILLS_ENABLED": "true",
                "CHAT_EDIT_ENABLED": "true",
                "GROQ_API_KEY": groq_key,
            })
            if args.evaluate_hybrid == "groq":
                os.environ["OLLAMA_BASE_URL"] = "disabled"
            elif args.evaluate_hybrid == "ollama":
                os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:11434"
                os.environ["OLLAMA_API_TOKEN"] = ""

        from alembic import command
        from alembic.config import Config
        import uvicorn

        from backend.database import SessionLocal
        from backend.models import Account, SavingsGoal, Subscription, Transaction, User, UserPreferences, UserProfile
        from backend.security import hash_password
        from backend.services.chat.chat_logic import month_offset
        from backend.services.chat.usage import IST

        config = Config(str(root / "alembic.ini"))
        config.set_main_option("script_location", str(root / "backend" / "alembic"))
        command.upgrade(config, "head")

        today = datetime.now(IST).date()
        with SessionLocal.begin() as session:
            account = User(
                public_id="local-chat-demo", username="moneywise_demo", username_lower="moneywise_demo",
                email="moneywise-demo@example.invalid", password_hash=hash_password("DemoOnly-420!"), is_admin=True,
            )
            account.profile = UserProfile(income=30_000, banking_connected=True, sms_consent=False)
            account.preferences = UserPreferences(show_tooltips=False, tour_completed=True)
            account.transactions = [
                Transaction(
                    external_id=entry_id, amount=amount, txn_type="debit", bucket="Wants",
                    category="Dining Out", txn_date=day.isoformat(),
                    note=f"Merchant: {'Coffee Shop' if args.hybrid_browser else 'Example Cafe'}", source_type="web",
                )
                for entry_id, amount, day in (
                    ("demo-cafe-a", 320, today),
                    ("demo-cafe-b", 180, today),
                    ("demo-cafe-last", 300, month_offset(today, -1)),
                )
            ]
            if args.hybrid_browser:
                account.transactions.extend(Transaction(**item) for item in _browser_expenses(today))
                primary = Account(external_id="demo-main-bank", bank="Demo Bank", nickname="Main Bank",
                                  account_type="savings", balance=24000)
                card = Account(external_id="demo-credit-card", bank="Demo Bank", nickname="Everyday Card",
                               account_type="credit_card", balance=18950, credit_limit=20000)
                account.accounts.extend((primary, card))
                for entry in account.transactions[:3]:
                    entry.account = card
                account.transactions.extend([
                    Transaction(external_id="demo-transfer-out", amount=1050, txn_type="debit", kind="transfer",
                                bucket="Transfer", category="Credit Card Payment", txn_date=today.isoformat(),
                                note="Credit card payment", source_type="web", account=primary),
                    Transaction(external_id="demo-transfer-in", amount=1050, txn_type="credit", kind="transfer",
                                bucket="Transfer", category="Credit Card Payment", txn_date=today.isoformat(),
                                note="Credit card payment", source_type="web", account=card),
                ])
            if args.understanding_demo:
                yesterday = (today - timedelta(days=1)).isoformat()
                account.transactions.extend(
                    Transaction(external_id=f"intent-{index}", amount=amount, txn_type="debit",
                                bucket="Needs", category="Other Needs", txn_date=yesterday,
                                note=f"Merchant: {merchant}", source_type="web")
                    for index, (merchant, amount) in enumerate((("Swiggy", 350), ("Swiggy", 850), ("Netflix", 199)))
                )
            account.subscriptions = [
                Subscription(
                    external_id="demo-stream", name="Streaming Service" if args.hybrid_browser else "Example Streaming", cost=199,
                    billing_date=12, last_used_date=(today - timedelta(days=45)).isoformat(),
                ),
                Subscription(
                    external_id="demo-music", name="Music Subscription" if args.hybrid_browser else "Example Music", cost=119,
                    billing_date=19, last_used_date=(today - timedelta(days=1)).isoformat(),
                ),
            ]
            account.goals = [
                SavingsGoal(
                    external_id="demo-goal", name="Emergency Fund", target=30_000,
                    linked_split_percent=50, created_date=month_offset(today, -2).isoformat(),
                ),
            ]
            account.transactions.extend(
                Transaction(
                    external_id=f"demo-goal-{offset}", amount=5_000, txn_type="debit",
                    bucket="Savings", category="Emergency Fund",
                    txn_date=month_offset(today, offset).isoformat(),
                    note="Goal Injection: Emergency Fund", source_type="web",
                )
                for offset in (-2, -1)
            )
            session.add(account)

        if evaluation:
            from backend.chat_evaluation import HYBRID_CASES, SQL_CASES, evaluate
            from backend.main import app

            if args.evaluate_sql and not 1 <= args.sql_start_at <= len(SQL_CASES):
                parser.error("Choose an existing SQL smoke-test case number.")
            mode = ("hybrid_cloud" if groq_key else "hybrid_local") if hybrid else "synthetic"
            cases = HYBRID_CASES if hybrid else SQL_CASES
            if not (evaluate(app, cases, start_at=args.sql_start_at, mode=mode)
                    if args.evaluate_sql or hybrid else evaluate(app)):
                raise SystemExit(1)
            return

        print(f"Open http://localhost:{args.port}/", flush=True)
        print("Local demo sign-in: moneywise_demo / DemoOnly-420!", flush=True)
        uvicorn.run("backend.main:app", host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
