import json
from datetime import datetime, timedelta
from time import monotonic

import httpx
import pytest

from backend.database import get_settings
from backend.models import Account, SavingsGoal, Subscription, Transaction, User, UserProfile
from backend.services.chat.chat_logic import spending
from backend.services.chat.llm import hybrid
from backend.services.chat.sql_sandbox import execute_sql
from backend.services.chat.usage import IST
from backend.tests.test_chat_text_gemini import admin, chat, grant
from backend.tests.test_phase2_auth_sync import client_and_db


def test_goal_matches_dashboard_and_trace_is_admin_only(client_and_db, monkeypatch):
    client, sessions = client_and_db
    monkeypatch.setenv("LLM_PROVIDER", "hybrid")
    monkeypatch.setenv("CHAT_TEXT_ALLOWLIST", "")
    get_settings.cache_clear()
    demo = admin(client, sessions, "moneywise_demo")
    other = admin(client, sessions, "another_admin")
    today = datetime.now(IST).date()
    with sessions.begin() as db:
        user = db.query(User).filter_by(username="moneywise_demo").one()
        user.profile = UserProfile(income=30000)
        from backend.services.chat.chat_logic import month_offset

        user.goals.append(SavingsGoal(external_id="goal", name="Emergency Fund", target=30000,
                                     linked_split_percent=50, created_date=month_offset(today, -2).isoformat()))
        for month in (-2, -1):
            user.transactions.append(Transaction(
                external_id=f"contribution-{month}", amount=5000, bucket="Savings",
                category="Emergency Fund", note="Goal Injection: Emergency Fund", txn_type="debit",
                txn_date=month_offset(today, month).isoformat(),
            ))
        user.subscriptions.extend([
            Subscription(external_id="stream", name="Streaming", cost=199, billing_date=1, last_used_date="2001-01-01"),
            Subscription(external_id="music", name="Music", cost=119, billing_date=2, last_used_date=today.isoformat()),
        ])
    receipt = grant(client, demo, "")
    try:
        result = chat(client, demo, receipt, "How far am I from completing my savings goal for emergency fund?").json()
        assert "₹19,000 of ₹30,000" in result["reply"]
        assert "₹11,000 left" in result["reply"] and "₹10,000 in contributions" in result["reply"]
        steps = {step["label"]: step["detail"] for step in result["executionTrace"]}
        assert "Emergency Fund" in steps["Matched the savings goal"]
        assert "₹10,000" in steps["Counted recorded contributions"]
        assert "₹9,000" in steps["Checked the goal card"]
        assert "6 months" in steps["Estimated completion from recorded contributions"]
        count = chat(client, demo, receipt, "How many subscriptions are active?").json()
        assert "2 tracked subscriptions" in count["reply"]
        unused = chat(client, demo, receipt, "Which subscription am I not using?").json()
        assert "₹199" in unused["reply"] and "₹318" not in unused["reply"]
        score = chat(client, demo, receipt, "Show my financial health trend").json()
        actual = client.get(f"/api/analytics/health-score?reference_date={today.isoformat()}", headers=demo).json()
        assert f"{actual['score']} out of 100" in score["reply"]
        voice = chat(client, demo, receipt, "Open Voice Quick-Add").json()
        assert voice["chatAction"] == "voice_quick_add"
        assert "executionTrace" in chat(client, other, grant(client, other, ""), "Show my health score").json()
    finally:
        get_settings.cache_clear()


def test_sql_snapshot_matches_budget_and_masks_query_literals(client_and_db):
    client, sessions = client_and_db
    owner = admin(client, sessions, "moneywise_demo")
    today = datetime.now(IST).date()
    with sessions.begin() as db:
        user = db.query(User).filter_by(username="moneywise_demo").one()
        card = Account(external_id="card", bank="Bank", nickname="Everyday Card", account_type="credit_card")
        hidden = Account(external_id="private", bank="Bank", nickname="Excluded", include_in_budget=False)
        user.accounts.extend([card, hidden])
        owner_id = user.id
        for index, (account, amount, kind, direction, bucket) in enumerate([
            (card, 800, "expense", "debit", "Wants"), (card, 100, "expense", "credit", "Wants"),
            (card, 800, "transfer", "debit", "Transfer"), (hidden, 400, "expense", "debit", "Wants"),
        ]):
            user.transactions.append(Transaction(
                external_id=str(index), account=account, amount=amount, kind=kind, txn_type=direction,
                bucket=bucket, category="Shopping", txn_date=today.isoformat(),
            ))
    expense_data = client.get("/api/user/data", headers=owner).json()["expenses"]
    assert spending(expense_data, today, today)["total"] == 700
    trace = []
    with sessions() as db:
        answer = execute_sql(db, owner_id, "SELECT SUM(spend_inr) FROM my_transactions "
                             "WHERE account_label = 'Everyday Card'", today, monotonic() + 3, trace=trace)
    assert "₹700" in answer["reply"]
    assert "Everyday Card" not in trace[0]["query"]
    assert "SELECT" in trace[0]["query"]


def test_vacation_goal_deadline_direct_and_after_clarification(client_and_db, monkeypatch):
    from backend.services.chat.chat_logic import month_offset

    client, sessions = client_and_db
    monkeypatch.setenv("LLM_PROVIDER", "hybrid")
    monkeypatch.setenv("CHAT_TEXT_ALLOWLIST", "")
    get_settings.cache_clear()
    owner = admin(client, sessions, "moneywise_demo")
    today = datetime.now(IST).date()
    with sessions.begin() as db:
        user = db.query(User).filter_by(username="moneywise_demo").one()
        user.profile = UserProfile(income=60000)
        for index, name in enumerate(("Vacation Saving Goal", "Emergency Fund")):
            user.goals.append(SavingsGoal(external_id=f"goal-{index}", name=name, target=30000,
                                         linked_split_percent=25, created_date=month_offset(today, -2).isoformat()))
        for month in (-2, -1):
            user.transactions.append(Transaction(
                external_id=f"vacation-{month}", amount=4512.50, bucket="Savings", category="Emergency Fund",
                note="Goal Injection: Vacation Saving Goal", txn_type="debit",
                txn_date=month_offset(today, month).isoformat(),
            ))
        user.transactions.append(Transaction(
            external_id="credit", amount=6500, bucket="Needs", category="Other Needs",
            kind="income", txn_type="credit", txn_date=today.isoformat(),
        ))
    receipt = grant(client, owner, "")
    exact = "if i wanna meet my target for vacation saving goal in 3 months how much do i need to save per month?"
    ambiguous = "If I want to reach my savings goal in 3 months, how much should I save per month?"
    try:
        assert "Which savings goal" in chat(client, owner, receipt, ambiguous).json()["reply"]
        for prompt, history in [
            (exact, []),
            ("vacation saving goal", [{"role": "user", "content": ambiguous}]),
            ("What about in 3 months?", [{"role": "user", "content": "How is my Vacation Saving Goal doing?"}]),
        ]:
            result = chat(client, owner, receipt, prompt, history).json()
            assert "₹6,991.67 per month" in result["reply"]
            assert "₹3,666.67" in result["reply"]
            assert result["goalCard"] == {
                "name": "Vacation Saving Goal", "target": 30000, "balance": 19000,
                "contributed": 9025, "remaining": 11000, "months": 3,
                "monthly": 6991.67, "cardMonthly": 3666.67,
            }
            step = next(s for s in result["executionTrace"] if s["label"] == "Calculated monthly savings for your deadline")
            assert "₹20,975 ÷ 3 months = ₹6,991.67" in step["detail"]
    finally:
        get_settings.cache_clear()


def test_chat_prepares_app_actions_and_answers_feature_questions(client_and_db, monkeypatch):
    client, sessions = client_and_db
    monkeypatch.setenv("LLM_PROVIDER", "hybrid")
    monkeypatch.setenv("CHAT_EDIT_ENABLED", "true")
    monkeypatch.setenv("CHAT_TEXT_ALLOWLIST", "")
    get_settings.cache_clear()
    owner = admin(client, sessions, "moneywise_demo")
    today = datetime.now(IST).date().isoformat()
    with sessions.begin() as db:
        user = db.query(User).filter_by(username="moneywise_demo").one()
        user.transactions.append(Transaction(external_id="holding", amount=2000, bucket="Savings",
                                 category="Mutual Funds", asset_type="Mutual Funds", is_investment=True,
                                 note="Index fund", txn_type="debit", txn_date=today))
        user.goals.append(SavingsGoal(external_id="trip", name="Vacation", target=30000,
                                     linked_split_percent=25, created_date=today))
        user.subscriptions.append(Subscription(external_id="music", name="Spotify", cost=119,
                                              billing_date=5, last_used_date=today))
    receipt = grant(client, owner, "")
    def ask(question):
        return chat(client, owner, receipt, question).json()
    try:
        draft = ask("can you add a new transaction to my ledger. i spent 20 rs on a snack put this under needs")["chatAction"]
        assert draft["type"] == "create_transaction"
        assert draft["draft"]["amount"] == 20 and draft["draft"]["bucket"] == "Needs"
        for question, action in (
            ("Add a goal called Japan for 20000", "create_goal"),
            ("Add a subscription named Netflix for 199", "create_subscription"),
            ("Delete goal Vacation", "delete_goal"),
            ("Delete subscription Spotify", "delete_subscription"),
            ("Delete my last transaction", "delete_transaction"),
        ):
            assert ask(question)["chatAction"]["type"] == action
        with sessions() as db:
            holding = db.query(Transaction).one()
            deletion = ask("Delete transaction Index fund")["chatAction"]
            assert deletion["id"] == holding.ledger_id
            assert deletion["rowVersion"] == holding.row_version
        assert "chatAction" not in ask("Delete all my transactions")
        assert "₹2,000" in ask("what are my current active investments")["reply"]
        for question, expected in (
            ("how do i add a saving goal?", "Create Savings Goal"),
            ("how do i add money toward a savings goal?", "Add Extra Saving"),
            ("how do i log a transaction?", "Log Transaction"),
            ("how do i filter transactions?", "filters above the ledger"),
            ("how do i add a subscription?", "Track Subscription"),
            ("how do i log an investment?", "Log Investment Asset"),
            ("where do i find my financial health score?", "Spend Analytics"),
            ("where is my available balance?", "Dashboard"),
            ("where do i report a bug?", "Report a Bug"),
            ("how do i withdraw AI consent?", "Withdraw AI consent"),
            ("how do i change my budget split?", "Save Split Allocations"),
            ("how do i change to light mode", "sun or moon"),
            ("where do i see my subcriptions", "sidebar"),
            ("how do i download my monthly audit", "Export PDF"),
            ("how do i re-enable onboarding", "Onboarding Walkthrough Tooltips"),
            ("how do i add another bank account", "Add Account"),
        ):
            guidance = ask(question)
            assert expected in guidance["reply"]
            assert guidance["toolsUsed"] == ["help"] and "chatAction" not in guidance
        with sessions() as db:
            assert db.query(Transaction).count() == db.query(SavingsGoal).count() == db.query(Subscription).count() == 1
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize("provider", ["ollama", "groq"])
def test_demo_trace_identifies_the_provider_and_masks_values(client_and_db, monkeypatch, provider):
    client, sessions = client_and_db
    owner = admin(client, sessions, "moneywise_demo")
    settings = {
        "LLM_PROVIDER": "hybrid", "CHAT_SQL_ENABLED": "true", "CHAT_SKILLS_ENABLED": "true",
        "CHAT_TEXT_ALLOWLIST": "moneywise_demo", "OLLAMA_BASE_URL": "disabled" if provider == "groq" else "",
        "OLLAMA_API_TOKEN": "", "GROQ_API_KEY": "fake-groq" if provider == "groq" else "",
    }
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    mode = "hybrid_cloud" if provider == "groq" else "hybrid_local"
    receipt = grant(client, owner, mode)

    def post(url, **kwargs):
        selected = json.dumps({
            "route": "sql", "sql": "SELECT COUNT(*) FROM my_transactions WHERE bucket = 'Needs'",
            "slots": {}, "skill": None, "confidence": 0.95, "clarification_question": None,
        })
        message = {"content": selected}
        payload = {"choices": [{"message": message}]} if provider == "groq" else {"message": message}
        return httpx.Response(200, request=httpx.Request("POST", url), json=payload)

    monkeypatch.setattr(hybrid.httpx, "post", post)
    try:
        result = chat(client, owner, receipt, "Count my Needs entries").json()
        assert result["toolsUsed"] == ["sql"]
        trace = result["executionTrace"]
        provider_step = next(step for step in trace if step["label"].startswith(f"{provider.title()} ·"))
        assert provider_step["detail"] == "Returned a usable proposal."
        query = next(step["query"] for step in trace if "query" in step)
        assert "SELECT" in query and "Needs" not in query
    finally:
        get_settings.cache_clear()

def test_chai_draft_and_taxi_deletion_preview(client_and_db, monkeypatch):
    client, sessions = client_and_db
    monkeypatch.setenv("LLM_PROVIDER", "hybrid")
    monkeypatch.setenv("CHAT_EDIT_ENABLED", "true")
    get_settings.cache_clear()
    owner = admin(client, sessions, "ride_owner")
    admin(client, sessions, "other_rider")
    receipt = grant(client, owner, "")
    today = datetime.now(IST).date()
    friday = today - timedelta(days=(today.weekday() - 4) % 7)

    def ride(key, day, amount):
        return Transaction(external_id=key, amount=amount, bucket="Needs", category="Transport",
                           note="Taxi ride", txn_type="debit", txn_date=day.isoformat())

    try:
        with sessions.begin() as db:
            user = db.query(User).filter_by(username="ride_owner").one()
            user.transactions.extend([ride("match", friday, 250), ride("wrong-date", friday - timedelta(days=1), 250),
                                      ride("wrong-amount", friday, 260)])
            other_user = db.query(User).filter_by(username="other_rider").one()
            other_user.transactions.append(ride("other", friday, 250))
        draft = chat(client, owner, receipt, "Put today's chai, ₹20, under Needs").json()["chatAction"]["draft"]
        assert (draft["amount"], draft["note"], draft["bucket"], draft["date"]) == (20, "chai", "Needs", today.isoformat())
        prompt = "Delete the ₹250 taxi from Friday"
        result = chat(client, owner, receipt, prompt).json()["chatAction"]
        with sessions.begin() as db:
            assert db.query(Transaction).filter_by(ledger_id=result["id"]).one().external_id == "match"
            user = db.query(User).filter_by(username="ride_owner").one()
            user.transactions.append(ride("duplicate", friday, 250))
        assert "chatAction" not in chat(client, owner, receipt, prompt).json()
        with sessions() as db:
            assert db.query(Transaction).count() == 5
    finally:
        get_settings.cache_clear()
