from copy import deepcopy

from app.core.flow_validator import validate_flow


def payment_reminder_flow():
    return {
        "flow_id": "payment_reminder",
        "version": 1,
        "start": "greet",
        "nodes": {
            "greet": {
                "type": "prompt",
                "text": "Hello, this is Sunrise Finance. Is this Mr Verma?",
                "next": "listen1",
            },
            "listen1": {
                "type": "collect",
                "timeout_seconds": 6,
                "max_retries": 2,
                "next": "intent1",
                "no_input": "bye_unreached",
            },
            "intent1": {
                "type": "ai_intent",
                "intents": ["yes", "no", "callback", "unclear"],
                "confidence_threshold": 0.7,
                "edges": {
                    "yes": "amount",
                    "no": "bye_wrong",
                    "callback": "bye_callback",
                    "unclear": "listen1",
                    "fallback": "human",
                },
            },
            "amount": {
                "type": "prompt",
                "text": "Your instalment of Rs 4,500 is overdue. Can you pay by Friday?",
                "next": "bye_done",
            },
            "human": {
                "type": "transfer",
                "queue_name": "collections",
            },
            "bye_done": {
                "type": "end",
                "reason": "completed",
            },
            "bye_wrong": {
                "type": "end",
                "reason": "wrong_number",
            },
            "bye_callback": {
                "type": "end",
                "reason": "callback",
            },
            "bye_unreached": {
                "type": "end",
                "reason": "no_input",
            },
        },
    }


def find_codes(flow):
    return {issue.code for issue in validate_flow(flow)}


def test_valid_payment_reminder_flow():
    flow = payment_reminder_flow()

    assert validate_flow(flow) == []


def test_missing_start_node_is_rejected():
    flow = payment_reminder_flow()
    flow["start"] = "nonexistent"

    issues = validate_flow(flow)

    assert "missing_start" in {issue.code for issue in issues}


def test_missing_edge_target_is_rejected():
    flow = payment_reminder_flow()
    flow["nodes"]["greet"]["next"] = "missing_node"

    issues = validate_flow(flow)

    assert any(
        issue.code == "missing_edge_target"
        and issue.node_id == "greet"
        for issue in issues
    )


def test_unreachable_node_is_rejected():
    flow = payment_reminder_flow()
    flow["nodes"]["orphan"] = {
        "type": "end",
        "reason": "unused",
    }

    issues = validate_flow(flow)

    assert any(
        issue.code == "unreachable_node"
        and issue.node_id == "orphan"
        for issue in issues
    )


def test_missing_required_field_is_rejected():
    flow = payment_reminder_flow()
    del flow["nodes"]["greet"]["text"]

    issues = validate_flow(flow)

    assert any(
        issue.code == "invalid_schema"
        and issue.node_id == "greet"
        for issue in issues
    )


def test_missing_ai_intent_edge_is_rejected():
    flow = payment_reminder_flow()
    del flow["nodes"]["intent1"]["edges"]["no"]

    issues = validate_flow(flow)

    assert any(
        issue.code == "missing_intent_edge"
        and issue.node_id == "intent1"
        for issue in issues
    )


def test_nonterminal_node_without_edges_is_rejected():
    flow = payment_reminder_flow()

    flow["nodes"]["intent1"]["edges"] = {
        "fallback": "human",
    }

    # Retain the other valid nodes so this test isolates the AI node.
    flow["nodes"]["intent1"]["intents"] = ["yes", "no", "callback", "unclear"]

    issues = validate_flow(flow)

    assert any(
        issue.code == "missing_intent_edge"
        for issue in issues
    )


def test_cycle_without_exit_is_rejected():
    flow = {
        "flow_id": "infinite_loop",
        "version": 1,
        "start": "collect",
        "nodes": {
            "collect": {
                "type": "collect",
                "timeout_seconds": 5,
                "max_retries": 2,
                "next": "intent",
                "no_input": "intent",
            },
            "intent": {
                "type": "ai_intent",
                "intents": ["unclear"],
                "confidence_threshold": 0.7,
                "edges": {
                    "unclear": "collect",
                    "fallback": "collect",
                },
            },
        },
    }

    issues = validate_flow(flow)

    assert "loop_no_exit" in {issue.code for issue in issues}


def test_cycle_without_bounded_retry_is_rejected():
    flow = {
        "flow_id": "unbounded_loop",
        "version": 1,
        "start": "collect",
        "nodes": {
            "collect": {
                "type": "collect",
                "timeout_seconds": 5,
                "max_retries": 0,
                "next": "intent",
                "no_input": "done",
            },
            "intent": {
                "type": "ai_intent",
                "intents": ["unclear"],
                "confidence_threshold": 0.7,
                "edges": {
                    "unclear": "collect",
                    "fallback": "done",
                },
            },
            "done": {
                "type": "end",
                "reason": "completed",
            },
        },
    }

    issues = validate_flow(flow)

    assert "unbounded_loop" in {issue.code for issue in issues}


def test_bounded_cycle_with_exit_is_accepted():
    flow = payment_reminder_flow()

    assert validate_flow(flow) == []


def test_input_flow_is_not_mutated():
    flow = payment_reminder_flow()
    original = deepcopy(flow)

    validate_flow(flow)

    assert flow == original


def test_ai_node_without_any_outgoing_edges_is_a_dead_end():
    flow = payment_reminder_flow()
    flow["nodes"]["intent1"]["edges"] = {}

    issues = validate_flow(flow)

    assert any(
        issue.code == "dead_end"
        and issue.node_id == "intent1"
        for issue in issues
    )
