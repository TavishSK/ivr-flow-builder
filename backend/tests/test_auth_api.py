import pytest
from app.core.database import build_engine
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'auth_test.db'}"
    database_engine = build_engine(database_url)

    application = create_app(
        database_engine=database_engine,
        demo_user_email="demo@ivr.local",
        demo_user_password="DemoPass123!",
        token_secret="test-only-secret-key",
    )

    with TestClient(application) as test_client:
        yield test_client

    database_engine.dispose()


def login(client):
    return client.post(
        "/api/auth/login",
        json={
            "email": "DEMO@IVR.LOCAL",
            "password": "DemoPass123!",
        },
    )


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_demo_user_is_seeded_and_can_login(client):
    response = login(client)

    assert response.status_code == 200

    data = response.json()

    assert data["token_type"] == "bearer"
    assert data["access_token"]
    assert data["expires_in"] == 3600


def test_invalid_password_is_rejected(client):
    response = client.post(
        "/api/auth/login",
        json={
            "email": "demo@ivr.local",
            "password": "IncorrectPassword",
        },
    )

    assert response.status_code == 401


def test_unknown_user_is_rejected(client):
    response = client.post(
        "/api/auth/login",
        json={
            "email": "unknown@ivr.local",
            "password": "SomePassword123",
        },
    )

    assert response.status_code == 401


def test_authenticated_user_can_access_profile(client):
    token_response = login(client)
    token = token_response.json()["access_token"]

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "demo@ivr.local"


def test_profile_requires_authentication(client):
    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_invalid_token_is_rejected(client):
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer invalid.token.value"},
    )

    assert response.status_code == 401


def test_token_tampering_is_rejected(client):
    token = login(client).json()["access_token"]

    parts = token.split(".")
    parts[2] = (
        ("A" if parts[2][0] != "A" else "B")
        + parts[2][1:]
    )

    tampered_token = ".".join(parts)

    response = client.get(
        "/api/auth/me",
        headers={
            "Authorization": f"Bearer {tampered_token}"
        },
    )

    assert response.status_code == 401


def test_login_rejects_unexpected_fields(client):
    response = client.post(
        "/api/auth/login",
        json={
            "email": "demo@ivr.local",
            "password": "DemoPass123!",
            "is_admin": True,
        },
    )

    assert response.status_code == 422
