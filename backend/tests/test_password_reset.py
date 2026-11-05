
import hashlib
from collections.abc import Generator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.database import Base, get_db
from app.main import app


# Separate in-memory SQLite database.
# These tests never connect to the real PostgreSQL database.
test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=test_engine,
)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    Base.metadata.create_all(bind=test_engine)

    app.dependency_overrides[get_db] = override_get_db

    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def test_lifespan(application):
        yield

    app.router.lifespan_context = test_lifespan

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.router.lifespan_context = original_lifespan
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


def register_user(client: TestClient) -> None:
    response = client.post(
        "/auth/register",
        json={
            "full_name": "Password Reset Tester",
            "email": "reset@example.com",
            "password": "SecureTestPassword123!",
        },
    )

    assert response.status_code == 201, response.text


def request_reset(
    client: TestClient,
    monkeypatch,
) -> str:
    captured = {}

    def fake_send_email(recipient: str, reset_url: str):
        captured["recipient"] = recipient
        captured["reset_url"] = reset_url

    monkeypatch.setattr(
        "app.main.send_password_reset_email",
        fake_send_email,
    )

    response = client.post(
        "/auth/forgot-password",
        json={"email": "reset@example.com"},
    )

    assert response.status_code == 200
    assert "message" in response.json()
    assert "reset_token" not in response.text

    assert captured["recipient"] == "reset@example.com"

    parsed_url = urlparse(captured["reset_url"])
    query = parse_qs(parsed_url.query)

    assert "reset_token" in query

    return query["reset_token"][0]


def test_forgot_password_sends_reset_email(
    client: TestClient,
    monkeypatch,
):
    register_user(client)

    token = request_reset(client, monkeypatch)

    assert len(token) >= 20

    db = TestingSessionLocal()
    try:
        record = db.scalar(
            select(models.PasswordResetToken)
        )

        assert record is not None
        assert record.used_at is None

        expected_hash = hashlib.sha256(
            token.encode("utf-8")
        ).hexdigest()

        # Only the hash is stored, never the raw token.
        assert record.token_hash == expected_hash
        assert record.token_hash != token
    finally:
        db.close()


def test_forgot_password_does_not_reveal_unknown_email(
    client: TestClient,
):
    response = client.post(
        "/auth/forgot-password",
        json={"email": "unknown@example.com"},
    )

    assert response.status_code == 200

    assert response.json() == {
        "message": (
            "If an account exists for that email, "
            "password-reset instructions will be sent."
        )
    }


def test_reset_password_changes_password(
    client: TestClient,
    monkeypatch,
):
    register_user(client)

    token = request_reset(client, monkeypatch)

    response = client.post(
        "/auth/reset-password",
        json={
            "token": token,
            "new_password": "AnotherSecurePassword456!",
        },
    )

    assert response.status_code == 200
    assert "successfully" in response.json()["message"]

    # The old password must no longer work.
    old_login = client.post(
        "/auth/login",
        json={
            "email": "reset@example.com",
            "password": "SecureTestPassword123!",
        },
    )

    assert old_login.status_code == 401

    # The new password must work.
    new_login = client.post(
        "/auth/login",
        json={
            "email": "reset@example.com",
            "password": "AnotherSecurePassword456!",
        },
    )

    assert new_login.status_code == 200
    assert "access_token" in new_login.json()


def test_reset_password_rejects_invalid_token(
    client: TestClient,
):
    response = client.post(
        "/auth/reset-password",
        json={
            "token": "invalid-token-value-123456789",
            "new_password": "AnotherSecurePassword456!",
        },
    )

    assert response.status_code == 400


def test_reset_password_rejects_expired_token(
    client: TestClient,
    monkeypatch,
):
    register_user(client)

    token = request_reset(client, monkeypatch)

    db = TestingSessionLocal()
    try:
        record = db.scalar(
            select(models.PasswordResetToken)
        )

        assert record is not None

        record.expires_at = (
            datetime.now(timezone.utc) - timedelta(minutes=5)
        )

        db.commit()
    finally:
        db.close()

    response = client.post(
        "/auth/reset-password",
        json={
            "token": token,
            "new_password": "AnotherSecurePassword456!",
        },
    )

    assert response.status_code == 400


def test_reset_password_token_can_only_be_used_once(
    client: TestClient,
    monkeypatch,
):
    register_user(client)

    token = request_reset(client, monkeypatch)

    first_response = client.post(
        "/auth/reset-password",
        json={
            "token": token,
            "new_password": "AnotherSecurePassword456!",
        },
    )

    assert first_response.status_code == 200

    second_response = client.post(
        "/auth/reset-password",
        json={
            "token": token,
            "new_password": "ThirdSecurePassword789!",
        },
    )

    assert second_response.status_code == 400
