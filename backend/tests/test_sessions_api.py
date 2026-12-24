import pytest
from app.core.database import build_engine
from app.main import create_app
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


@pytest.fixture
def authenticated_client(tmp_path):
    database_path = tmp_path / "sessions_test.db"
    database_engine = build_engine(
        f"sqlite:///{database_path}"
    )

    application = create_app(
        database_engine=database_engine,
        demo_user_email="session-test@ivr.local",
        demo_user_password="SessionTest123!",
        token_secret="test-session-token-secret",
    )

    try:
        with TestClient(application) as client:
            login_response = client.post(
                "/api/auth/login",
                json={
                    "email": "session-test@ivr.local",
                    "password": "SessionTest123!",
                },
            )

            assert login_response.status_code == 200

            token = login_response.json()["access_token"]
            headers = {
                "Authorization": f"Bearer {token}",
            }

            yield client, headers, token

    finally:
        database_engine.dispose()


def flow_payload(flow_id="session_test"):
    return {
        "flow_id": flow_id,
        "name": "Session Test Flow",
        "description": "Flow used by session API tests.",
        "start": "welcome",
        "nodes": {
            "welcome": {
                "type": "prompt",
                "text": "Welcome to the simulator.",
                "next": "collect_reply",
            },
            "collect_reply": {
                "type": "collect",
                "timeout_seconds": 2,
                "max_retries": 0,
                "next": "completed",
                "no_input": "no_response",
                "save_as": "caller_reply",
            },
            "completed": {
                "type": "end",
                "reason": "completed",
            },
            "no_response": {
                "type": "end",
                "reason": "no_input",
            },
        },
    }


def create_flow(client, headers, flow_id="session_test"):
    response = client.post(
        "/api/flows",
        headers=headers,
        json=flow_payload(flow_id),
    )

    assert response.status_code == 201, response.text

    return response.json()


def create_session(
    client,
    headers,
    flow_id="session_test",
    version=1,
):
    response = client.post(
        "/api/sessions",
        headers=headers,
        json={
            "flow_id": flow_id,
            "version": version,
        },
    )

    assert response.status_code == 201, response.text

    return response.json()


def authenticate_websocket(websocket, token):
    websocket.send_json(
        {
            "type": "auth",
            "token": token,
        }
    )

    response = websocket.receive_json()

    assert response["type"] == "authenticated"


def receive_until(websocket, expected_type):
    received = []

    while True:
        message = websocket.receive_json()
        received.append(message)

        if message["type"] == expected_type:
            return message, received


def complete_websocket_session(
    websocket,
    token,
    caller_input="Hello from the caller",
):
    authenticate_websocket(websocket, token)

    started = websocket.receive_json()
    assert started["type"] == "session_started"

    _, initial_messages = receive_until(
        websocket,
        "input_required",
    )

    assert any(
        message.get("event", {}).get("event_type") == "prompt"
        for message in initial_messages
    )

    websocket.send_json(
        {
            "type": "input",
            "text": caller_input,
        }
    )

    completed, final_messages = receive_until(
        websocket,
        "session_completed",
    )

    return completed, initial_messages + final_messages


def test_session_creation_requires_authentication(
    authenticated_client,
):
    client, _, _ = authenticated_client

    response = client.post(
        "/api/sessions",
        json={
            "flow_id": "missing",
            "version": 1,
        },
    )

    assert response.status_code == 401


def test_create_session_pins_requested_flow_version(
    authenticated_client,
):
    client, headers, _ = authenticated_client

    create_flow(client, headers)

    second_version_payload = flow_payload()
    second_version_payload["nodes"]["welcome"]["text"] = (
        "Updated welcome message."
    )

    version_response = client.post(
        "/api/flows/session_test/versions",
        headers=headers,
        json={
            "start": second_version_payload["start"],
            "nodes": second_version_payload["nodes"],
        },
    )

    assert version_response.status_code == 201
    assert version_response.json()["version"] == 2

    created = create_session(
        client,
        headers,
        version=1,
    )

    assert created["flow_id"] == "session_test"
    assert created["flow_version"] == 1
    assert created["status"] == "created"
    assert created["websocket_path"].endswith(
        f"/{created['session_id']}/ws"
    )

    detail = client.get(
        f"/api/sessions/{created['session_id']}",
        headers=headers,
    )

    assert detail.status_code == 200
    assert detail.json()["flow_version"] == 1
    assert detail.json()["status"] == "created"


def test_missing_flow_version_returns_404(
    authenticated_client,
):
    client, headers, _ = authenticated_client

    response = client.post(
        "/api/sessions",
        headers=headers,
        json={
            "flow_id": "does_not_exist",
            "version": 1,
        },
    )

    assert response.status_code == 404


def test_session_list_and_detail_require_authentication(
    authenticated_client,
):
    client, headers, _ = authenticated_client

    create_flow(client, headers)
    created = create_session(client, headers)

    list_response = client.get("/api/sessions")
    detail_response = client.get(
        f"/api/sessions/{created['session_id']}"
    )

    assert list_response.status_code == 401
    assert detail_response.status_code == 401


def test_session_listing_supports_pagination(
    authenticated_client,
):
    client, headers, _ = authenticated_client

    create_flow(client, headers)

    create_session(client, headers)
    create_session(client, headers)

    response = client.get(
        "/api/sessions?limit=1&offset=0",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert len(response.json()["items"]) == 1


def test_websocket_streams_events_and_persists_session(
    authenticated_client,
):
    client, headers, token = authenticated_client

    create_flow(client, headers)
    created = create_session(client, headers)
    session_id = created["session_id"]

    with client.websocket_connect(
        f"/api/sessions/{session_id}/ws"
    ) as websocket:
        completed, messages = complete_websocket_session(
            websocket,
            token,
        )

    assert completed["status"] == "ended"
    assert completed["end_reason"] == "completed"
    assert completed["variables"]["caller_reply"] == (
        "Hello from the caller"
    )

    detail_response = client.get(
        f"/api/sessions/{session_id}",
        headers=headers,
    )

    assert detail_response.status_code == 200

    detail = detail_response.json()

    assert detail["status"] == "ended"
    assert detail["flow_version"] == 1

    event_response = client.get(
        f"/api/sessions/{session_id}/events",
        headers=headers,
    )

    assert event_response.status_code == 200

    events = event_response.json()["items"]
    event_types = [
        event["event_type"]
        for event in events
    ]

    assert "prompt" in event_types
    assert "collect_wait" in event_types
    assert "caller_input" in event_types
    assert "ended" in event_types
    assert len(events) > 0

    assert any(
        message.get("event", {}).get("event_type") == "ended"
        for message in messages
    )


def test_websocket_rejects_invalid_token(
    authenticated_client,
):
    client, headers, _ = authenticated_client

    create_flow(client, headers)
    created = create_session(client, headers)

    with client.websocket_connect(
        f"/api/sessions/{created['session_id']}/ws"
    ) as websocket:
        websocket.send_json(
            {
                "type": "auth",
                "token": "invalid.token.value",
            }
        )

        with pytest.raises(WebSocketDisconnect):
            websocket.receive_json()


def test_websocket_session_can_only_start_once(
    authenticated_client,
):
    client, headers, token = authenticated_client

    create_flow(client, headers)
    created = create_session(client, headers)
    session_id = created["session_id"]

    with client.websocket_connect(
        f"/api/sessions/{session_id}/ws"
    ) as websocket:
        completed, _ = complete_websocket_session(
            websocket,
            token,
        )

    assert completed["status"] == "ended"

    with client.websocket_connect(
        f"/api/sessions/{session_id}/ws"
    ) as websocket:
        websocket.send_json(
            {
                "type": "auth",
                "token": token,
            }
        )

        rejection = websocket.receive_json()

        assert rejection["type"] == "error"
        assert rejection["code"] == "session_already_started"

        with pytest.raises(WebSocketDisconnect):
            websocket.receive_json()


def test_caller_disconnect_is_persisted(
    authenticated_client,
):
    client, headers, token = authenticated_client

    create_flow(client, headers)
    created = create_session(client, headers)
    session_id = created["session_id"]

    with client.websocket_connect(
        f"/api/sessions/{session_id}/ws"
    ) as websocket:
        authenticate_websocket(websocket, token)

        started = websocket.receive_json()
        assert started["type"] == "session_started"

        receive_until(
            websocket,
            "input_required",
        )

        websocket.send_json(
            {"type": "disconnect"}
        )

        completed, messages = receive_until(
            websocket,
            "session_completed",
        )

    assert completed["status"] == "disconnected"
    assert completed["end_reason"] == "caller_disconnected"

    assert any(
        message.get("event", {}).get("event_type")
        == "caller_disconnected"
        for message in messages
    )

    detail = client.get(
        f"/api/sessions/{session_id}",
        headers=headers,
    )

    assert detail.status_code == 200
    assert detail.json()["status"] == "disconnected"


def test_session_event_history_supports_pagination(
    authenticated_client,
):
    client, headers, token = authenticated_client

    create_flow(client, headers)
    created = create_session(client, headers)
    session_id = created["session_id"]

    with client.websocket_connect(
        f"/api/sessions/{session_id}/ws"
    ) as websocket:
        complete_websocket_session(
            websocket,
            token,
        )

    response = client.get(
        f"/api/sessions/{session_id}/events?limit=2&offset=0",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] >= 4
    assert len(response.json()["items"]) == 2


def test_session_events_require_authentication(
    authenticated_client,
):
    client, headers, _ = authenticated_client

    create_flow(client, headers)
    created = create_session(client, headers)

    response = client.get(
        f"/api/sessions/{created['session_id']}/events"
    )

    assert response.status_code == 401
