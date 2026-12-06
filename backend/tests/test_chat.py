"""Integration tests for the admin-only assistant."""

from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.database import Settings
from backend.models import User
from backend.security import ApiError, create_access_token
from backend.services.chat.llm.base import LLMResponse
from backend.services.chat.llm.fake import FakeProvider
from backend.services.chat.usage import reserve_slot
from backend.tests.test_phase2_auth_sync import client_and_db


def test_chat_access_tracks_current_admin_status(client_and_db):
    client, session_factory = client_and_db
    assert client.post("/api/chat", json={}).status_code == 401
    registered = client.post("/api/auth/register", json={
        "username": "chat_admin",
        "email": "chat_admin@example.com",
        "password": "SyntheticPassword123!",
    })
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    assert client.get("/api/user/data", headers=headers).json()["capabilities"] == {"chat": False}


def test_fake_provider_script_is_ordered():
    provider = FakeProvider([LLMResponse(text="first"), LLMResponse(text="second")])
    assert provider.complete([], set(), 1).text == "first"
    assert provider.complete([], set(), 1).text == "second"


def test_atomic_chat_quota(client_and_db):
    client, sessions = client_and_db
    response = client.post("/api/auth/register", json={
        "username": "quota_test",
        "email": "quota_test@example.com",
        "password": "SyntheticPassword123!",
    })
    assert response.status_code == 201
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
    assert client.post("/api/chat", headers=headers, json={}).status_code == 403

    with session_factory() as db:
        user = db.query(User).filter_by(username_lower="chat_admin").one()
        user.is_admin = True
        db.commit()
        expired = create_access_token(
            subject=user.username_lower, public_id=user.public_id, expires_delta=timedelta(minutes=-1),
        )

    assert client.get("/api/user/data", headers=headers).json()["capabilities"] == {"chat": True}
    assert client.post("/api/chat", headers=headers, json={}).status_code == 503
    assert client.post("/api/chat", headers={"Authorization": f"Bearer {expired}"}, json={}).status_code == 401

    with session_factory() as db:
        db.query(User).filter_by(username_lower="chat_admin").one().is_admin = False
        db.commit()

    assert client.post("/api/chat", headers=headers, json={}).status_code == 403
    assert client.get("/api/user/data", headers=headers).json()["capabilities"] == {"chat": False}

    assert client.post("/api/chat", headers=headers, json={}).status_code == 403

    with session_factory() as db:
        user = db.query(User).filter_by(username_lower="chat_admin").one()
        user.is_admin = True
        db.commit()
        expired = create_access_token(
            subject=user.username_lower, public_id=user.public_id, expires_delta=timedelta(minutes=-1),
        )

    assert client.get("/api/user/data", headers=headers).json()["capabilities"] == {"chat": True}
    assert client.post("/api/chat", headers=headers, json={}).status_code == 503
    assert client.post("/api/chat", headers={"Authorization": f"Bearer {expired}"}, json={}).status_code == 401

    with session_factory() as db:
        db.query(User).filter_by(username_lower="chat_admin").one().is_admin = False
        db.commit()

    assert client.post("/api/chat", headers=headers, json={}).status_code == 403
    assert client.get("/api/user/data", headers=headers).json()["capabilities"] == {"chat": False}
