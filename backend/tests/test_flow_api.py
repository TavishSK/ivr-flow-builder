import pytest
from app.core.database import build_engine
from app.engine.runtime import RuntimeEngine
from app.main import create_app
from app.services.session_repository import SessionRepository
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


@pytest.fixture
def client(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'flow_api_test.db'}"
    database_engine = build_engine(database_url)

    application = create_app(
        database_engine=database_engine,
        demo_user_email="demo@ivr.local",
        demo_user_password="DemoPass123!",
        token_secret="test-only-flow-api-secret",
    )

    with TestClient(application) as test_client:
        yield test_client

    database_engine.dispose()


def get_token(client):
    response = client.post(
        "/api/auth/login",
        json={
            "email": "demo@ivr.local",
            "password": "DemoPass123!",
        },
    )

    assert response.status_code == 200

    return response.json()["access_token"]


def auth_headers(client):
    return {
        "Authorization": f"Bearer {get_token(client)}"
    }


def flow_payload(flow_id="test_flow", name="Test Flow"):
    return {
        "flow_id": flow_id,
        "name": name,
        "description": "Synthetic flow used in API tests.",
        "start": "greeting",
        "nodes": {
            "greeting": {
                "type": "prompt",
                "text": "Welcome to the test flow.",
                "next": "completed",
            },
            "completed": {
                "type": "end",
                "reason": "completed",
            },
        },
    }


def flow_content(text="Updated welcome message."):
    return {
        "start": "greeting",
        "nodes": {
            "greeting": {
                "type": "prompt",
                "text": text,
                "next": "completed",
            },
            "completed": {
                "type": "end",
                "reason": "completed",
            },
        },
    }


def create_flow(client, flow_id="test_flow"):
    response = client.post(
        "/api/flows",
        json=flow_payload(flow_id=flow_id),
        headers=auth_headers(client),
    )

    assert response.status_code == 201

    return response.json()


def test_flow_creation_requires_authentication(client):
    response = client.post(
        "/api/flows",
        json=flow_payload(),
    )

    assert response.status_code == 401


def test_create_and_retrieve_flow(client):
    created = create_flow(client)

    assert created["flow_id"] == "test_flow"
    assert created["version"]["version"] == 1
    assert created["version"]["is_published"] is False

    response = client.get(
        "/api/flows/test_flow",
        headers=auth_headers(client),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["flow_id"] == "test_flow"
    assert data["name"] == "Test Flow"
    assert data["latest_version"]["version"] == 1
    assert data["published_version"] is None


def test_duplicate_flow_creation_returns_conflict(client):
    create_flow(client)

    response = client.post(
        "/api/flows",
        json=flow_payload(),
        headers=auth_headers(client),
    )

    assert response.status_code == 409


def test_invalid_flow_is_rejected_before_saving(client):
    payload = flow_payload()

    payload["nodes"]["greeting"]["next"] = "missing_node"

    response = client.post(
        "/api/flows",
        json=payload,
        headers=auth_headers(client),
    )

    assert response.status_code == 422

    detail = response.json()["detail"]

    assert detail["code"] == "flow_validation_failed"

    assert any(
        issue["code"] == "missing_edge_target"
        for issue in detail["issues"]
    )

    listing = client.get(
        "/api/flows",
        headers=auth_headers(client),
    )

    assert listing.json()["total"] == 0


def test_save_version_increments_version_number(client):
    create_flow(client)

    response = client.post(
        "/api/flows/test_flow/versions",
        json=flow_content(),
        headers=auth_headers(client),
    )

    assert response.status_code == 201
    assert response.json()["version"] == 2
    assert response.json()["is_published"] is False


def test_old_flow_version_remains_unchanged(client):
    create_flow(client)

    client.post(
        "/api/flows/test_flow/versions",
        json=flow_content("Version two message."),
        headers=auth_headers(client),
    )

    version_one = client.get(
        "/api/flows/test_flow/versions/1",
        headers=auth_headers(client),
    )

    version_two = client.get(
        "/api/flows/test_flow/versions/2",
        headers=auth_headers(client),
    )

    assert version_one.status_code == 200
    assert version_two.status_code == 200

    assert (
        version_one.json()["flow"]["nodes"]["greeting"]["text"]
        == "Welcome to the test flow."
    )

    assert (
        version_two.json()["flow"]["nodes"]["greeting"]["text"]
        == "Version two message."
    )


def test_publish_version_and_replace_previous_publication(client):
    create_flow(client)

    client.post(
        "/api/flows/test_flow/versions",
        json=flow_content("Version two."),
        headers=auth_headers(client),
    )

    first_publish = client.post(
        "/api/flows/test_flow/versions/1/publish",
        headers=auth_headers(client),
    )

    assert first_publish.status_code == 200
    assert first_publish.json()["is_published"] is True

    second_publish = client.post(
        "/api/flows/test_flow/versions/2/publish",
        headers=auth_headers(client),
    )

    assert second_publish.status_code == 200
    assert second_publish.json()["is_published"] is True

    versions = client.get(
        "/api/flows/test_flow/versions",
        headers=auth_headers(client),
    ).json()

    published = [
        version
        for version in versions["items"]
        if version["is_published"]
    ]

    assert len(published) == 1
    assert published[0]["version"] == 2


def test_existing_session_remains_pinned_to_original_version(client):
    create_flow(client)

    with Session(client.app.state.database_engine) as database:
        repository = SessionRepository(database)

        version_one = repository.get_flow_version(1)

        assert version_one is not None

        original_flow = version_one.flow_json.copy()

        session = RuntimeEngine().create_session(
            version_one.flow_json,
            session_id="pinned-session-001",
        )

        repository.create_session(
            session,
            version_one.id,
        )

        original_version_id = version_one.id

    # Save and publish version 2 while the version 1 session exists.
    save_response = client.post(
        "/api/flows/test_flow/versions",
        json=flow_content("Published version two."),
        headers=auth_headers(client),
    )

    assert save_response.status_code == 201

    publish_response = client.post(
        "/api/flows/test_flow/versions/2/publish",
        headers=auth_headers(client),
    )

    assert publish_response.status_code == 200

    with Session(client.app.state.database_engine) as database:
        repository = SessionRepository(database)

        saved_session = repository.get_session(
            "pinned-session-001"
        )

        saved_version_one = repository.get_flow_version(
            original_version_id
        )

        assert saved_session is not None
        assert saved_version_one is not None

        assert (
            saved_session.flow_version_id
            == original_version_id
        )

        assert saved_version_one.flow_json == original_flow

        assert (
            saved_version_one.version_number == 1
        )


def test_list_flows_supports_pagination(client):
    create_flow(client, "flow_one")
    create_flow(client, "flow_two")
    create_flow(client, "flow_three")

    response = client.get(
        "/api/flows?limit=2&offset=1",
        headers=auth_headers(client),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 3
    assert len(data["items"]) == 2
    assert data["limit"] == 2
    assert data["offset"] == 1


def test_list_versions_returns_saved_versions(client):
    create_flow(client)

    for index in range(2, 5):
        response = client.post(
            "/api/flows/test_flow/versions",
            json=flow_content(f"Version {index}."),
            headers=auth_headers(client),
        )

        assert response.status_code == 201

    response = client.get(
        "/api/flows/test_flow/versions",
        headers=auth_headers(client),
    )

    assert response.status_code == 200

    versions = response.json()["items"]

    assert [item["version"] for item in versions] == [4, 3, 2, 1]


def test_missing_flow_returns_404(client):
    response = client.get(
        "/api/flows/does_not_exist",
        headers=auth_headers(client),
    )

    assert response.status_code == 404


def test_missing_version_returns_404(client):
    create_flow(client)

    response = client.post(
        "/api/flows/test_flow/versions/99/publish",
        headers=auth_headers(client),
    )

    assert response.status_code == 404


def test_invalid_version_cannot_be_saved(client):
    create_flow(client)

    invalid_content = flow_content()
    invalid_content["nodes"]["greeting"]["next"] = "missing"

    response = client.post(
        "/api/flows/test_flow/versions",
        json=invalid_content,
        headers=auth_headers(client),
    )

    assert response.status_code == 422

    versions = client.get(
        "/api/flows/test_flow/versions",
        headers=auth_headers(client),
    ).json()

    assert versions["total"] == 1


def test_flow_read_requires_authentication(client):
    response = client.get("/api/flows")

    assert response.status_code == 401


def test_flow_version_write_requires_authentication(client):
    create_flow(client)

    response = client.post(
        "/api/flows/test_flow/versions",
        json=flow_content(),
    )

    assert response.status_code == 401
