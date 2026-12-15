"""Access, rate limits, and keyless assistant integration tests."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from backend.database import Settings, get_settings
from backend.models import ChatUsage, User
from backend.security import ApiError, create_access_token
from backend.services.chat.llm.base import LLMResponse
from backend.services.chat.llm.fake import FakeProvider
from backend.services.chat.usage import reserve_slot
from backend.tests.test_phase2_auth_sync import client_and_db


def register(client, username):
    response = client.post("/api/auth/register", json={
        "username": username,
        "email": f"{username}@example.com",
        "password": "SyntheticPassword123!",
    })
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_signed_in_chat_access_and_admin_trace(client_and_db, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    get_settings.cache_clear()
    try:
        client, sessions = client_and_db
        message = {"message": "How much did I spend?"}
        assert client.post("/api/chat", json=message).status_code == 401
        headers = register(client, "chat_admin")
        assert client.get("/api/user/data", headers=headers).json()["capabilities"]["chat"] is True
        assert client.post("/api/chat", headers=headers, json=message).status_code == 403

        with sessions() as db:
            user = db.query(User).filter_by(username_lower="chat_admin").one()
            user.is_admin = True
            db.commit()
            expired = create_access_token(
                subject=user.username_lower, public_id=user.public_id, expires_delta=timedelta(minutes=-1),
            )

        assert client.get("/api/user/data", headers=headers).json()["capabilities"]["chat"] is True
        assert client.post("/api/chat", headers=headers, json=message).status_code == 403
        grant = client.put("/api/chat/consent", headers=headers, json={"adult": True, "accepted": True})
        assert grant.status_code == 200
        message["consentReceipt"] = grant.json()["receipt"]
        response = client.post("/api/chat", headers=headers, json=message)
        assert response.status_code == 200
        assert "No transactions yet" in response.json()["reply"]
        assert "executionTrace" in response.json()
        assert client.post("/api/chat", headers=headers, json={**message, "message": "a" * 5000}).status_code == 400
        assert client.post("/api/chat", headers={"Authorization": f"Bearer {expired}"}, json=message).status_code == 401

        with sessions() as db:
            db.query(User).filter_by(username_lower="chat_admin").one().is_admin = False
            db.commit()

        response = client.post("/api/chat", headers=headers, json=message)
        assert response.status_code == 200
        assert "executionTrace" not in response.json()
        assert client.get("/api/user/data", headers=headers).json()["capabilities"]["chat"] is True
        with sessions() as db:
            assert db.query(ChatUsage).count() == 2
    finally:
        get_settings.cache_clear()


def test_fake_provider_script_is_ordered():
    provider = FakeProvider([LLMResponse(text="first"), LLMResponse(text="second")])
    assert provider.complete([], set(), 1).text == "first"
    assert provider.complete([], set(), 1).text == "second"


def test_atomic_chat_quota(client_and_db):
    client, sessions = client_and_db
    register(client, "quota_test")
    with sessions() as db:
        user_id = db.query(User).filter_by(username_lower="quota_test").one().id

    def attempt(_):
        with sessions() as db:
            try:
                reserve_slot(db, user_id, Settings(chat_minute_user_limit=1))
            except ApiError as error:
                assert error.status_code == 429
                return False
            return True

    with ThreadPoolExecutor(max_workers=4) as executor:
        assert sum(executor.map(attempt, range(4))) == 1

def test_default_chat_minute_limit_allows_thirty_requests(client_and_db, monkeypatch):
    monkeypatch.delenv("CHAT_MINUTE_USER_LIMIT", raising=False)
    client, sessions = client_and_db
    register(client, "minute_limit")
    # Keep the daily limits out of the way so the 31st request tests the minute cap.
    settings = Settings(_env_file=None, chat_daily_user_limit=100)
    with sessions() as db:
        user_id = db.query(User).filter_by(username_lower="minute_limit").one().id
        for _ in range(30):
            reserve_slot(db, user_id, settings, apply_global_chat_limit=False)
        try:
            reserve_slot(db, user_id, settings, apply_global_chat_limit=False)
        except ApiError as error:
            assert error.status_code == 429
        else:
            raise AssertionError("The 31st request should exceed the rolling minute cap")
