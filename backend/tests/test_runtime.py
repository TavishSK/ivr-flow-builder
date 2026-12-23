import asyncio

import pytest
from app.engine.runtime import (
    CallerDisconnected,
    FlowRuntimeError,
    RuntimeEngine,
)
from app.services.rule_classifier import (
    IntentClassificationError,
    RuleClassification,
)


def basic_flow():
    return {
        "flow_id": "basic_test",
        "version": 1,
        "start": "welcome",
        "nodes": {
            "welcome": {
                "type": "prompt",
                "text": "Welcome to the service.",
                "next": "collect_name",
            },
            "collect_name": {
                "type": "collect",
                "timeout_seconds": 5,
                "max_retries": 1,
                "next": "goodbye",
                "no_input": "no_response",
                "save_as": "customer_name",
            },
            "goodbye": {
                "type": "end",
                "reason": "completed",
            },
            "no_response": {
                "type": "end",
                "reason": "no_input",
            },
        },
    }


def ai_flow():
    return {
        "flow_id": "ai_test",
        "version": 1,
        "start": "welcome",
        "nodes": {
            "welcome": {
                "type": "prompt",
                "text": "How can I help?",
                "next": "collect_reply",
            },
            "collect_reply": {
                "type": "collect",
                "timeout_seconds": 5,
                "max_retries": 1,
                "next": "classify",
                "no_input": "no_response",
                "save_as": "caller_reply",
            },
            "classify": {
                "type": "ai_intent",
                "intents": ["yes", "no", "callback", "unclear"],
                "confidence_threshold": 0.7,
                "edges": {
                    "yes": "success",
                    "no": "wrong",
                    "callback": "callback_transfer",
                    "unclear": "clarification",
                    "fallback": "human_transfer",
                },
            },
            "success": {
                "type": "end",
                "reason": "accepted",
            },
            "wrong": {
                "type": "end",
                "reason": "declined",
            },
            "clarification": {
                "type": "end",
                "reason": "unclear",
            },
            "callback_transfer": {
                "type": "transfer",
                "queue_name": "callback_support",
            },
            "human_transfer": {
                "type": "transfer",
                "queue_name": "general_support",
            },
            "no_response": {
                "type": "end",
                "reason": "no_input",
            },
        },
    }


def branch_flow():
    return {
        "flow_id": "branch_test",
        "version": 1,
        "start": "collect_customer",
        "nodes": {
            "collect_customer": {
                "type": "collect",
                "timeout_seconds": 5,
                "max_retries": 0,
                "next": "customer_branch",
                "no_input": "no_response",
                "save_as": "customer_type",
            },
            "customer_branch": {
                "type": "branch",
                "conditions": [
                    {
                        "field": "customer_type",
                        "operator": "eq",
                        "value": "premium",
                        "target": "premium_end",
                    }
                ],
                "default": "standard_end",
            },
            "premium_end": {
                "type": "end",
                "reason": "premium",
            },
            "standard_end": {
                "type": "end",
                "reason": "standard",
            },
            "no_response": {
                "type": "end",
                "reason": "no_input",
            },
        },
    }


def run_engine(engine, session, input_provider):
    return asyncio.run(
        engine.run(session, input_provider)
    )


def test_prompt_collect_and_end_execution():
    engine = RuntimeEngine()
    session = engine.create_session(basic_flow())

    async def provider(session, node):
        return "Tavish"

    result = run_engine(engine, session, provider)

    assert result.status == "ended"
    assert result.end_reason == "completed"
    assert result.variables["customer_name"] == "Tavish"
    assert result.variables["last_input"] == "Tavish"

    event_types = [
        event.event_type for event in result.events
    ]

    assert "prompt" in event_types
    assert "collect_wait" in event_types
    assert "caller_input" in event_types
    assert "ended" in event_types


def test_ai_intent_routes_to_correct_allowed_edge():
    engine = RuntimeEngine()
    session = engine.create_session(ai_flow())

    async def provider(session, node):
        return "Haan, yes"

    result = run_engine(engine, session, provider)

    assert result.status == "ended"
    assert result.end_reason == "accepted"

    decision = next(
        event
        for event in result.events
        if event.event_type == "ai_decision"
    )

    assert decision.data["intent"] == "yes"
    assert decision.data["decision_path"] == "rules"
    assert decision.data["target"] == "success"


def test_low_confidence_uses_fallback_edge():
    engine = RuntimeEngine()
    session = engine.create_session(ai_flow())

    async def provider(session, node):
        return "The weather is nice."

    result = run_engine(engine, session, provider)

    assert result.status == "transferred"
    assert result.transfer_queue == "general_support"

    decision = next(
        event
        for event in result.events
        if event.event_type == "ai_decision"
    )

    assert decision.data["decision_path"] == "fallback"
    assert decision.data["fallback_reason"] == (
        "below_confidence_threshold"
    )


def test_unsupported_intent_uses_fallback_edge():
    def invalid_classifier(text):
        return RuleClassification(
            intent="arbitrary_node",
            confidence=0.99,
            reason="test_invalid_intent",
        )

    engine = RuntimeEngine(
        intent_classifier=invalid_classifier
    )
    session = engine.create_session(ai_flow())

    async def provider(session, node):
        return "Test input"

    result = run_engine(engine, session, provider)

    assert result.status == "transferred"
    assert result.transfer_queue == "general_support"

    decision = next(
        event
        for event in result.events
        if event.event_type == "ai_decision"
    )

    assert decision.data["fallback_reason"] == "intent_not_allowed"


def test_branch_selects_matching_condition():
    engine = RuntimeEngine()
    session = engine.create_session(branch_flow())

    async def provider(session, node):
        return "premium"

    result = run_engine(engine, session, provider)

    assert result.status == "ended"
    assert result.end_reason == "premium"


def test_branch_uses_default_when_condition_does_not_match():
    engine = RuntimeEngine()
    session = engine.create_session(branch_flow())

    async def provider(session, node):
        return "standard"

    result = run_engine(engine, session, provider)

    assert result.status == "ended"
    assert result.end_reason == "standard"


def test_collect_timeout_retries_then_uses_no_input():
    engine = RuntimeEngine()
    flow = basic_flow()
    flow["nodes"]["collect_name"]["timeout_seconds"] = 0.01
    session = engine.create_session(flow)

    attempts = 0

    async def provider(session, node):
        nonlocal attempts
        attempts += 1
        await asyncio.sleep(0.05)
        return "late response"

    result = run_engine(engine, session, provider)

    assert attempts == 2
    assert result.status == "ended"
    assert result.end_reason == "no_input"

    retry_events = [
        event
        for event in result.events
        if event.event_type == "collect_retry"
    ]

    assert len(retry_events) == 1


def test_caller_disconnection_ends_session_cleanly():
    engine = RuntimeEngine()
    session = engine.create_session(basic_flow())

    async def provider(session, node):
        raise CallerDisconnected()

    result = run_engine(engine, session, provider)

    assert result.status == "disconnected"
    assert result.end_reason == "caller_disconnected"

    assert any(
        event.event_type == "caller_disconnected"
        for event in result.events
    )


def test_collect_loop_has_a_bounded_retry_budget():
    flow = {
        "flow_id": "bounded_loop",
        "version": 1,
        "start": "collect",
        "nodes": {
            "collect": {
                "type": "collect",
                "timeout_seconds": 5,
                "max_retries": 1,
                "next": "intent",
                "no_input": "no_response",
                "save_as": "reply",
            },
            "intent": {
                "type": "ai_intent",
                "intents": ["unclear"],
                "confidence_threshold": 0.7,
                "edges": {
                    "unclear": "collect",
                    "fallback": "no_response",
                },
            },
            "no_response": {
                "type": "end",
                "reason": "retry_limit_reached",
            },
        },
    }

    def unclear_classifier(text):
        return RuleClassification(
            intent="unclear",
            confidence=0.95,
            reason="simulated_unclear",
        )

    engine = RuntimeEngine(
        intent_classifier=unclear_classifier
    )
    session = engine.create_session(flow)

    async def provider(session, node):
        return "Something unclear"

    result = run_engine(engine, session, provider)

    assert result.status == "ended"
    assert result.end_reason == "retry_limit_reached"

    exhausted = [
        event
        for event in result.events
        if event.event_type == "collect_exhausted"
    ]

    assert len(exhausted) == 1


def test_session_keeps_original_flow_version_snapshot():
    flow = basic_flow()
    engine = RuntimeEngine()

    session = engine.create_session(flow)

    session.flow.nodes["welcome"].text = (
        "Modified session copy."
    )

    # The original flow data remains unchanged.
    assert flow["nodes"]["welcome"]["text"] == (
        "Welcome to the service."
    )


def test_engine_stops_when_maximum_steps_is_reached():
    flow = {
        "flow_id": "step_limit",
        "version": 1,
        "start": "first",
        "nodes": {
            "first": {
                "type": "prompt",
                "text": "First",
                "next": "second",
            },
            "second": {
                "type": "prompt",
                "text": "Second",
                "next": "done",
            },
            "done": {
                "type": "end",
                "reason": "completed",
            },
        },
    }

    engine = RuntimeEngine(max_steps=1)
    session = engine.create_session(flow)

    async def provider(session, node):
        return None

    result = run_engine(engine, session, provider)

    assert result.status == "failed"
    assert result.end_reason == "max_steps_exceeded"


def test_invalid_flow_cannot_start_a_session():
    engine = RuntimeEngine()

    invalid_flow = {
        "flow_id": "invalid",
        "version": 1,
        "start": "missing",
        "nodes": {
            "end": {
                "type": "end",
                "reason": "completed",
            }
        },
    }

    with pytest.raises(FlowRuntimeError):
        engine.create_session(invalid_flow)


def test_finished_session_cannot_be_run_again():
    engine = RuntimeEngine()
    session = engine.create_session(basic_flow())

    async def provider(session, node):
        return "Tavish"

    result = run_engine(engine, session, provider)
    original_event_count = len(result.events)

    second_result = run_engine(engine, result, provider)

    assert second_result.status == "ended"
    assert len(second_result.events) == original_event_count


def test_classifier_error_uses_fallback_edge():
    def failing_classifier(text):
        raise IntentClassificationError(
            "Simulated classifier failure"
        )

    engine = RuntimeEngine(
        intent_classifier=failing_classifier
    )
    session = engine.create_session(ai_flow())

    async def provider(session, node):
        return "Some caller input"

    result = run_engine(engine, session, provider)

    assert result.status == "transferred"
    assert result.transfer_queue == "general_support"

    decision = next(
        event
        for event in result.events
        if event.event_type == "ai_decision"
    )

    assert decision.data["decision_path"] == "fallback"
    assert decision.data["fallback_reason"] == "classifier_error"


def test_runtime_uses_injected_ai_service():
    from app.services.ai_intent_service import AIIntentService
    from app.services.ollama_client import ModelIntent

    class FakeClient:
        async def classify_intent(self, caller_text, intents):
            return ModelIntent(
                intent="yes",
                confidence=0.95,
            )

    service = AIIntentService(client=FakeClient())
    engine = RuntimeEngine(ai_intent_service=service)
    session = engine.create_session(ai_flow())

    async def provider(session, node):
        return "Yes, absolutely"

    result = run_engine(engine, session, provider)

    assert result.status == "ended"
    assert result.end_reason == "accepted"

    decision = next(
        event
        for event in result.events
        if event.event_type == "ai_decision"
    )

    assert decision.data["decision_path"] == "model"
    assert decision.data["intent"] == "yes"


def test_runtime_continues_when_injected_model_times_out():
    from app.services.ai_intent_service import AIIntentService

    class SlowClient:
        async def classify_intent(self, caller_text, intents):
            await asyncio.sleep(0.1)

    service = AIIntentService(
        client=SlowClient(),
        timeout_seconds=0.01,
    )

    engine = RuntimeEngine(ai_intent_service=service)
    session = engine.create_session(ai_flow())

    async def provider(session, node):
        return "Haan bilkul"

    result = run_engine(engine, session, provider)

    assert result.status == "ended"
    assert result.end_reason == "accepted"

    decision = next(
        event
        for event in result.events
        if event.event_type == "ai_decision"
    )

    assert decision.data["decision_path"] == "rules"
    assert decision.data["fallback_reason"] == "model_timeout"
    assert decision.data["target"] == "success"
