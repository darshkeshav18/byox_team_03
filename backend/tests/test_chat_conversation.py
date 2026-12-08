"""Regression checks for real local chat requests and their recent turns."""

from datetime import datetime

from backend.database import get_settings
from backend.services.chat.usage import IST
from backend.tests.test_chat_text_gemini import admin, chat, grant
from backend.tests.test_phase2_auth_sync import client_and_db


def test_screenshot_conversation_and_budget_scope(client_and_db, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini_free")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("CHAT_MINUTE_USER_LIMIT", "10")
    get_settings.cache_clear()
    try:
        client, sessions = client_and_db
        headers = admin(client, sessions, "conversation_admin")
        receipt = grant(client, headers, "")
        today = datetime.now(IST).date()
        saved = client.post("/api/user/data", headers=headers, json={
            "profile": {"income": 30000},
            "ledgerChanges": {"creates": [{"key": "example", "expense": {
                "date": today.isoformat(), "amount": 500, "bucket": "Wants", "category": "Dining Out",
            }}]},
        })
        assert saved.status_code == 200
        conversation = []

        def ask(question, tool):
            result = chat(client, headers, receipt, question, conversation[-6:])
            assert result.status_code == 200
            data = result.json()
            assert data["toolsUsed"] == ([tool] if tool else [])
            conversation.extend([
                {"role": "user", "content": question},
                {"role": "assistant", "content": data["reply"]},
            ])
            return data["reply"]

        assert "₹500" in ask("Tell me about my spending", "spending")
        assert "₹8,500 left" in ask("tell me about my budget", "budget")
        assert "Which budget" in ask("how much money can i spend this month?", None)
        assert "Which budget" in ask("no how much money left to spend this month??", None)
        assert ask("Wants", "budget").startswith("₹8,500 left in your Wants budget this month")
        assert ask("And how much money do I have left to spend?", "budget").startswith("₹8,500 left")
        assert "₹500" in ask("What did I spend on food this month?", "spending")
        assert "No transaction data" in ask("What about last month?", "spending")
        assert "Which budget" in ask("How much can I spend?", None)
    finally:
        get_settings.cache_clear()


def test_help_uses_approved_paths(client_and_db, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini_free")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    try:
        client, sessions = client_and_db
        headers = admin(client, sessions, "help_admin")
        receipt = grant(client, headers, "")
        split = chat(client, headers, receipt, "How do I change my 50/30/20 split?").json()
        assert split["toolsUsed"] == ["help"]
        assert "Modify Budget Parameters" in split["reply"] and "Save Split Allocations" in split["reply"]
        excel = chat(client, headers, receipt, "How do I export to Excel?").json()
        assert excel["toolsUsed"] == ["help"]
        assert "Excel export isn't available" in excel["reply"] and "Monthly Audit" in excel["reply"]
    finally:
        get_settings.cache_clear()

def test_unseen_intent_conversation(client_and_db, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini_free")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("CHAT_MINUTE_USER_LIMIT", "20")
    get_settings.cache_clear()
    try:
        client, sessions = client_and_db
        headers = admin(client, sessions, "intent_paraphrases")
        receipt = grant(client, headers, "")
        today = datetime.now(IST).date()
        assert client.post("/api/user/data", headers=headers, json={
            "profile": {"income": 30000},
            "ledgerChanges": {"creates": [{"key": "example", "expense": {
                "date": today.isoformat(), "amount": 500, "bucket": "Wants", "category": "Dining Out",
                "note": "Merchant: Example Cafe",
            }}]},
        }).status_code == 200
        assert client.post("/api/chat/search/index", headers=headers, json={"consentReceipt": receipt}).status_code == 200
        turns = []

        def ask(question, expected, tool=None):
            result = chat(client, headers, receipt, question, turns[-6:])
            assert result.status_code == 200
            data = result.json()
            assert data["toolsUsed"] == ([tool] if tool else [])
            assert expected in data["reply"]
            turns.extend([{"role": "user", "content": question}, {"role": "assistant", "content": data["reply"]}])

        ask("Do I have any headroom left in my budget?", "Which budget")
        ask("Wants?", "₹8,500 left", "budget")
        ask("Actually Needs?", "₹15,000 left", "budget")
        ask("Aur kitna paisa bacha?", "₹15,000 left", "budget")
        ask("Any headroom left to spend?", "₹15,000 left", "budget")
        ask("What bills am I still paying every month?", "No subscriptions", "subscriptions")
        ask("How much room is left to spend now?", "Which budget")
        ask("How much did Example Cafe cost me this month?", "₹500", "merchant_spending")
        ask("Actually, yesterday?", "No indexed payments", "merchant_spending")
        ask("What about this month?", "₹500", "merchant_spending")
        ask("Where did my money go this month?", "₹500", "spending")
        ask("Am I burning through my budget too quickly?", "on track", "budget")
    finally:
        get_settings.cache_clear()
