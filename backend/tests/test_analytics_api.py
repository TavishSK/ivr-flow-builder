from datetime import UTC, datetime, timedelta

import pytest
from app.core.database import build_engine
from app.main import create_app
from app.models.db_models import (
    FlowVersionRecord,
    SessionEventRecord,
    SessionRecord,
)
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session


@pytest.fixture
def analytics_client(tmp_path):
    database_path = tmp_path / "analytics_test.db"
    database_engine = build_engine(
        f"sqlite:///{database_path}"
    )

    application = create_app(
        database_engine=database_engine,
        demo_user_email="analytics-test@ivr.local",
        demo_user_password="AnalyticsTest123!",
        token_secret="test-analytics-token-secret",
    )

    try:
        with TestClient(application) as client:
            login = client.post(
                "/api/auth/login",
                json={
                    "email": "analytics-test@ivr.local",
                    "password": "AnalyticsTest123!",
                },
            )
            assert login.status_code == 200

            token = login.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            yield client, headers, database_engine

    finally:
        database_engine.dispose()


def analytics_flow_payload():
    return {
        "flow_id": "analytics_flow",
        "name": "Analytics Test Flow",
        "description": "Synthetic analytics fixture.",
        "start": "welcome",
        "nodes": {
            "welcome": {
                "type": "prompt",
                "text": "Welcome.",
                "next": "done",
            },
            "done": {
                "type": "end",
                "reason": "completed",
            },
        },
    }


def create_analytics_flow(client, headers):
    response = client.post(
        "/api/flows",
        headers=headers,
        json=analytics_flow_payload(),
    )

    assert response.status_code == 201, response.text


def seed_analytics_records(database_engine):
    statuses = [
        "ended",
        "transferred",
        "disconnected",
        "failed",
        "running",
        "created",
    ]

    now = datetime.now(UTC)

    with Session(database_engine) as database:
        version = database.scalar(
            select(FlowVersionRecord).where(
                FlowVersionRecord.flow_id == "analytics_flow",
                FlowVersionRecord.version_number == 1,
            )
        )

        assert version is not None

        session_ids = []

        for index, session_status in enumerate(statuses):
            session_id = f"analytics-session-{index + 1}"
            session_ids.append(session_id)

            database.add(
                SessionRecord(
                    id=session_id,
                    flow_version_id=version.id,
                    status=session_status,
                    current_node_id="done",
                    session_variables={},
                    retry_state={},
                    started_at=(
                        now + timedelta(seconds=index)
                    ).isoformat(),
                    ended_at=(
                        now.isoformat()
                        if session_status in {
                            "ended",
                            "transferred",
                            "disconnected",
                            "failed",
                        }
                        else None
                    ),
                )
            )

        database.flush()

        event_examples = [
            {
                "event_type": "ai_decision",
                "node_id": "classify",
                "event_data": {
                    "intent": "yes",
                    "confidence": 0.95,
                    "decision_path": "model",
                    "use_fallback": False,
                    "latency_ms": 120.0,
                    "model_intent": "yes",
                    "model_confidence": 0.95,
                    "model_latency_ms": 115.0,
                    "model_attempts": 1,
                    "model_failures": 0,
                    "invalid_model_responses": 0,
                },
            },
            {
                "event_type": "ai_decision",
                "node_id": "classify",
                "event_data": {
                    "intent": "unclear",
                    "confidence": 0.4,
                    "decision_path": "fallback",
                    "use_fallback": True,
                    "fallback_reason": "below_confidence_threshold",
                    "latency_ms": 790.0,
                    "model_intent": "unclear",
                    "model_confidence": 0.4,
                    "model_latency_ms": 785.0,
                    "model_attempts": 1,
                    "model_failures": 0,
                    "invalid_model_responses": 0,
                },
            },
            {
                "event_type": "ai_decision",
                "node_id": "classify",
                "event_data": {
                    "intent": "yes",
                    "confidence": 0.95,
                    "decision_path": "rules",
                    "use_fallback": False,
                    "fallback_reason": "model_timeout",
                    "latency_ms": 3000.0,
                    "model_intent": None,
                    "model_confidence": None,
                    "model_latency_ms": 2990.0,
                    "model_attempts": 1,
                    "model_failures": 1,
                    "invalid_model_responses": 0,
                },
            },
            {
                "event_type": "caller_input",
                "node_id": "collect",
                "event_data": {
                    "input": "Haan bilkul",
                    "saved_as": "reply",
                },
            },
            {
                "event_type": "prompt",
                "node_id": "welcome",
                "event_data": {
                    "text": "Welcome.",
                },
            },
        ]

        for index, example in enumerate(event_examples):
            database.add(
                SessionEventRecord(
                    session_id=session_ids[0],
                    node_id=example["node_id"],
                    event_type=example["event_type"],
                    event_data=example["event_data"],
                    created_at=(
                        now + timedelta(seconds=10 + index)
                    ).isoformat(),
                )
            )

        database.commit()


def test_analytics_endpoint_requires_authentication(
    analytics_client,
):
    client, _, _ = analytics_client

    response = client.get(
        "/api/flows/analytics_flow/analytics"
    )

    assert response.status_code == 401


def test_missing_flow_analytics_returns_404(
    analytics_client,
):
    client, headers, _ = analytics_client

    response = client.get(
        "/api/flows/missing_flow/analytics",
        headers=headers,
    )

    assert response.status_code == 404


def test_empty_flow_analytics_returns_zero_metrics(
    analytics_client,
):
    client, headers, _ = analytics_client

    create_analytics_flow(client, headers)

    response = client.get(
        "/api/flows/analytics_flow/analytics",
        headers=headers,
    )

    assert response.status_code == 200

    analytics = response.json()

    assert analytics["sessions"]["total"] == 0
    assert analytics["sessions"]["completion_rate_percent"] == 0
    assert analytics["events"]["total"] == 0
    assert analytics["ai"]["decision_count"] == 0
    assert analytics["ai"]["fallback_rate_percent"] == 0
    assert analytics["ai"]["model_latency_ms"]["p50"] is None


def test_flow_analytics_aggregates_sessions_and_statuses(
    analytics_client,
):
    client, headers, database_engine = analytics_client

    create_analytics_flow(client, headers)
    seed_analytics_records(database_engine)

    response = client.get(
        "/api/flows/analytics_flow/analytics",
        headers=headers,
    )

    assert response.status_code == 200

    analytics = response.json()
    sessions = analytics["sessions"]

    assert sessions["total"] == 6
    assert sessions["by_status"]["ended"] == 1
    assert sessions["by_status"]["transferred"] == 1
    assert sessions["by_status"]["disconnected"] == 1
    assert sessions["by_status"]["failed"] == 1
    assert sessions["by_status"]["running"] == 1
    assert sessions["by_status"]["created"] == 1

    assert sessions["completion_rate_percent"] == 16.67
    assert sessions["transfer_rate_percent"] == 16.67
    assert sessions["disconnect_rate_percent"] == 16.67
    assert sessions["failure_rate_percent"] == 16.67


def test_flow_analytics_calculates_ai_metrics(
    analytics_client,
):
    client, headers, database_engine = analytics_client

    create_analytics_flow(client, headers)
    seed_analytics_records(database_engine)

    response = client.get(
        "/api/flows/analytics_flow/analytics",
        headers=headers,
    )

    assert response.status_code == 200

    ai = response.json()["ai"]

    assert ai["decision_count"] == 3
    assert ai["fallback_count"] == 1
    assert ai["fallback_rate_percent"] == 33.33

    assert ai["intent_counts"]["yes"] == 2
    assert ai["intent_counts"]["unclear"] == 1

    assert ai["model_result_count"] == 2
    assert ai["model_attempts"] == 3
    assert ai["model_failures"] == 1

    assert ai["model_latency_ms"]["count"] == 3
    assert ai["model_latency_ms"]["p50"] == 785.0
    assert ai["model_latency_ms"]["p95"] is not None

    assert ai["decision_latency_ms"]["count"] == 3
    assert ai["decision_latency_ms"]["p50"] == 790.0


def test_flow_analytics_counts_runtime_events(
    analytics_client,
):
    client, headers, database_engine = analytics_client

    create_analytics_flow(client, headers)
    seed_analytics_records(database_engine)

    response = client.get(
        "/api/flows/analytics_flow/analytics",
        headers=headers,
    )

    assert response.status_code == 200

    events = response.json()["events"]

    assert events["total"] == 5
    assert events["by_type"]["ai_decision"] == 3
    assert events["by_type"]["caller_input"] == 1
    assert events["by_type"]["prompt"] == 1
    assert events["caller_input_count"] == 1
