
from collections.abc import Generator
from contextlib import asynccontextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app import models


# An isolated, in-memory SQLite database for tests.
# This does not connect to or modify the real PostgreSQL database.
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
    # Ensure SQLAlchemy knows about the Ticket and User models.
    Base.metadata.create_all(bind=test_engine)

    app.dependency_overrides[get_db] = override_get_db

    # Skip the normal app lifespan, which creates tables on PostgreSQL.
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


def register_test_user(
    client: TestClient,
    email: str = "staff@example.com",
    password: str = "SecureTestPassword123!",
) -> dict:
    response = client.post(
        "/auth/register",
        json={
            "full_name": "Test Staff",
            "email": email,
            "password": password,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def login_test_user(
    client: TestClient,
    email: str = "staff@example.com",
    password: str = "SecureTestPassword123!",
) -> str:
    response = client.post(
        "/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


@pytest.fixture()
def authenticated_client(client: TestClient) -> TestClient:
    register_test_user(client)
    token = login_test_user(client)
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


def create_test_ticket(
    client: TestClient,
    title: str = "Laptop problem",
    description: str = "Laptop will not start",
    requester_name: str = "Test Staff",
    priority: str = "medium",
) -> dict:
    response = client.post(
        "/tickets",
        json={
            "title": title,
            "description": description,
            "requester_name": requester_name,
            "requester_email": "teststaff@example.com",
            "requester_phone": None,
            "sms_consent": False,
            "priority": priority,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_register_user(client: TestClient):
    response = client.post(
        "/auth/register",
        json={
            "full_name": "Test Staff",
            "email": "newstaff@example.com",
            "password": "SecureTestPassword123!",
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["full_name"] == "Test Staff"
    assert data["email"] == "newstaff@example.com"
    assert "id" in data
    assert "created_at" in data
    assert "hashed_password" not in data
    assert "password" not in data


def test_register_duplicate_email(client: TestClient):
    register_test_user(client)

    response = client.post(
        "/auth/register",
        json={
            "full_name": "Another Staff Member",
            "email": "staff@example.com",
            "password": "AnotherSecurePassword123!",
        },
    )

    assert response.status_code == 409


def test_register_rejects_short_password(client: TestClient):
    response = client.post(
        "/auth/register",
        json={
            "full_name": "Test Staff",
            "email": "shortpass@example.com",
            "password": "short",
        },
    )

    assert response.status_code == 422


def test_login_returns_access_token(client: TestClient):
    register_test_user(client)

    response = client.post(
        "/auth/login",
        json={
            "email": "staff@example.com",
            "password": "SecureTestPassword123!",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str)
    assert len(data["access_token"]) > 0


def test_login_rejects_wrong_password(client: TestClient):
    register_test_user(client)

    response = client.post(
        "/auth/login",
        json={
            "email": "staff@example.com",
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401


def test_current_user_requires_login(client: TestClient):
    response = client.get("/auth/me")

    assert response.status_code == 401


def test_current_user_returns_logged_in_user(
    authenticated_client: TestClient,
):
    response = authenticated_client.get("/auth/me")

    assert response.status_code == 200
    assert response.json()["email"] == "staff@example.com"


def test_ticket_endpoints_require_login(client: TestClient):
    list_response = client.get("/tickets")
    create_response = client.post(
        "/tickets",
        json={
            "title": "Login required test",
            "description": "Testing authentication",
            "requester_name": "Test Staff",
            "priority": "medium",
        },
    )
    update_response = client.patch(
        "/tickets/1/status",
        json={"status": "closed"},
    )

    assert list_response.status_code == 401
    assert create_response.status_code == 401
    assert update_response.status_code == 401


def test_create_ticket(authenticated_client: TestClient):
    ticket = create_test_ticket(authenticated_client)

    assert ticket["id"] > 0
    assert ticket["title"] == "Laptop problem"
    assert ticket["description"] == "Laptop will not start"
    assert ticket["requester_name"] == "Test Staff"
    assert ticket["priority"] == "medium"
    assert ticket["status"] == "open"


def test_list_tickets(authenticated_client: TestClient):
    create_test_ticket(
        authenticated_client,
        title="First ticket",
    )
    create_test_ticket(
        authenticated_client,
        title="Second ticket",
    )

    response = authenticated_client.get("/tickets")

    assert response.status_code == 200
    tickets = response.json()
    assert len(tickets) == 2
    assert {ticket["title"] for ticket in tickets} == {
        "First ticket",
        "Second ticket",
    }


@pytest.mark.parametrize(
    "new_status",
    ["open", "in_progress", "resolved", "closed"],
)
def test_update_ticket_status(
    authenticated_client: TestClient,
    new_status: str,
):
    ticket = create_test_ticket(authenticated_client)

    response = authenticated_client.patch(
        f"/tickets/{ticket['id']}/status",
        json={"status": new_status},
    )

    assert response.status_code == 200
    assert response.json()["status"] == new_status


def test_update_ticket_status_rejects_invalid_status(
    authenticated_client: TestClient,
):
    ticket = create_test_ticket(authenticated_client)

    response = authenticated_client.patch(
        f"/tickets/{ticket['id']}/status",
        json={"status": "invalid_status"},
    )

    assert response.status_code == 422


def test_update_nonexistent_ticket_returns_404(
    authenticated_client: TestClient,
):
    response = authenticated_client.patch(
        "/tickets/999999/status",
        json={"status": "closed"},
    )

    assert response.status_code == 404


def test_update_ticket_status_preserves_existing_ticket_details(
    authenticated_client: TestClient,
):
    ticket = create_test_ticket(
        authenticated_client,
        title="Network connection issue",
        description="Cannot connect to the office network",
        requester_name="Alex Staff",
        priority="high",
    )

    response = authenticated_client.patch(
        f"/tickets/{ticket['id']}/status",
        json={"status": "in_progress"},
    )

    assert response.status_code == 200
    updated_ticket = response.json()

    assert updated_ticket["status"] == "in_progress"
    assert updated_ticket["title"] == "Network connection issue"
    assert (
        updated_ticket["description"]
        == "Cannot connect to the office network"
    )
    assert updated_ticket["requester_name"] == "Alex Staff"
    assert updated_ticket["priority"] == "high"


def test_staff_share_the_same_ticket_workspace(
    client: TestClient,
):
    register_test_user(
        client,
        email="firststaff@example.com",
    )
    first_token = login_test_user(
        client,
        email="firststaff@example.com",
    )
    client.headers.update(
        {"Authorization": f"Bearer {first_token}"}
    )

    ticket = create_test_ticket(
        client,
        title="Shared workspace ticket",
    )

    # Log in as a second staff member.
    register_test_user(
        client,
        email="secondstaff@example.com",
    )
    second_token = login_test_user(
        client,
        email="secondstaff@example.com",
    )
    client.headers.update(
        {"Authorization": f"Bearer {second_token}"}
    )

    response = client.get("/tickets")

    assert response.status_code == 200
    assert any(
        item["id"] == ticket["id"]
        for item in response.json()
    )


def test_admin_users_requires_login(client: TestClient):
    response = client.get("/admin/users")
    assert response.status_code == 401


def test_staff_cannot_list_users(authenticated_client: TestClient):
    response = authenticated_client.get("/admin/users")
    assert response.status_code == 403
    assert response.json()["detail"] == "Administrator access is required."


def test_admin_can_list_users(client: TestClient):
    register_test_user(client)

    db = TestingSessionLocal()
    try:
        user = db.query(models.User).filter_by(
            email="staff@example.com"
        ).first()
        assert user is not None
        user.role = "admin"
        db.commit()
    finally:
        db.close()

    token = login_test_user(client)
    client.headers.update({"Authorization": f"Bearer {token}"})

    response = client.get("/admin/users")

    assert response.status_code == 200
    users = response.json()
    assert len(users) == 1
    assert users[0]["email"] == "staff@example.com"
    assert users[0]["role"] == "admin"

