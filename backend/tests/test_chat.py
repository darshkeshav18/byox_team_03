"""Integration tests for the admin-only assistant."""

from datetime import timedelta

from backend.models import User
from backend.security import create_access_token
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
