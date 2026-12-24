import pytest
from app.core.flow_validator import validate_flow
from app.schemas.flow import FlowDefinition
from scripts.load_test import (
    build_flow_payload,
    latency_summary,
    percentile,
    websocket_base_url,
)


def test_load_test_flow_is_valid():
    flow_data = build_flow_payload("test_load_flow")
    flow = FlowDefinition.model_validate({
        "flow_id": flow_data["flow_id"],
        "version": 1,
        "start": flow_data["start"],
        "nodes": flow_data["nodes"],
    })

    assert validate_flow(flow) == []


def test_load_test_flow_contains_only_deterministic_nodes():
    flow = build_flow_payload("test_load_flow")

    node_types = {
        node["type"]
        for node in flow["nodes"].values()
    }

    assert node_types == {"prompt", "collect", "end"}
    assert "ai_intent" not in node_types


def test_percentile_calculations():
    assert percentile([10.0, 20.0, 30.0], 50) == 20.0
    assert percentile([10.0, 20.0, 30.0], 95) == 29.0
    assert percentile([], 50) is None


def test_latency_summary_handles_empty_and_populated_values():
    empty = latency_summary([])

    assert empty["count"] == 0
    assert empty["p50_ms"] is None
    assert empty["p95_ms"] is None

    summary = latency_summary([10.0, 20.0, 30.0])

    assert summary["count"] == 3
    assert summary["min_ms"] == 10.0
    assert summary["mean_ms"] == 20.0
    assert summary["p50_ms"] == 20.0
    assert summary["p95_ms"] == 29.0
    assert summary["max_ms"] == 30.0


def test_websocket_base_url_supports_http_and_https():
    assert websocket_base_url(
        "http://127.0.0.1:8000"
    ) == "ws://127.0.0.1:8000"

    assert websocket_base_url(
        "https://example.test"
    ) == "wss://example.test"


def test_websocket_base_url_rejects_invalid_url():
    with pytest.raises(ValueError):
        websocket_base_url("127.0.0.1:8000")
