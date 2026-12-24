import asyncio

from app.services.ai_intent_service import AIIntentService
from app.services.ollama_client import (
    InvalidModelResponse,
    ModelIntent,
    OllamaTimeoutError,
    OllamaUnavailableError,
)

INTENTS = ["yes", "no", "callback", "unclear"]


class FakeModelClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = 0

    async def classify_intent(self, caller_text, intents):
        self.calls += 1

        response = self.responses.pop(0)

        if isinstance(response, BaseException):
            raise response

        return response


def run_service(service, **kwargs):
    return asyncio.run(
        service.classify(
            caller_text=kwargs.get("caller_text", "Haan bilkul"),
            node_id=kwargs.get("node_id", "intent_node"),
            intents=kwargs.get("intents", INTENTS),
            confidence_threshold=kwargs.get(
                "confidence_threshold", 0.7
            ),
            flow_id=kwargs.get("flow_id", "test_flow"),
            flow_version=kwargs.get("flow_version", 1),
        )
    )


def test_valid_model_response_uses_model_path():
    client = FakeModelClient(
        ModelIntent(intent="yes", confidence=0.95)
    )
    service = AIIntentService(client=client)

    result = run_service(service)

    assert result.intent == "yes"
    assert result.confidence == 0.95
    assert result.decision_path == "model"
    assert result.use_fallback is False
    assert client.calls == 1


def test_recent_same_node_input_uses_cache():
    client = FakeModelClient(
        ModelIntent(intent="yes", confidence=0.95)
    )
    service = AIIntentService(client=client)

    first = run_service(service)
    second = run_service(service)

    assert first.decision_path == "model"
    assert second.decision_path == "cache"
    assert second.intent == first.intent
    assert second.latency_ms == 0
    assert client.calls == 1


def test_cache_is_separated_by_node():
    client = FakeModelClient(
        ModelIntent(intent="yes", confidence=0.95),
        ModelIntent(intent="yes", confidence=0.95),
    )
    service = AIIntentService(client=client)

    first = run_service(service, node_id="intent_a")
    second = run_service(service, node_id="intent_b")

    assert first.decision_path == "model"
    assert second.decision_path == "model"
    assert client.calls == 2


def test_cache_is_separated_by_flow_version():
    client = FakeModelClient(
        ModelIntent(intent="yes", confidence=0.95),
        ModelIntent(intent="no", confidence=0.95),
    )
    service = AIIntentService(client=client)

    first = run_service(service, flow_version=1)
    second = run_service(service, flow_version=2)

    assert first.intent == "yes"
    assert second.intent == "no"
    assert client.calls == 2


def test_invalid_response_retries_once_then_falls_back():
    client = FakeModelClient(
        InvalidModelResponse("Invalid JSON"),
        InvalidModelResponse("Still invalid"),
    )
    service = AIIntentService(client=client)

    result = run_service(service)

    assert client.calls == 2
    assert result.decision_path == "fallback"
    assert result.use_fallback is True
    assert result.fallback_reason == "invalid_response_after_retry"


def test_invalid_response_then_valid_response_succeeds():
    client = FakeModelClient(
        InvalidModelResponse("Invalid JSON"),
        ModelIntent(intent="yes", confidence=0.95),
    )
    service = AIIntentService(client=client)

    result = run_service(service)

    assert client.calls == 2
    assert result.intent == "yes"
    assert result.decision_path == "model"
    assert result.use_fallback is False


def test_unknown_intent_is_retried_and_then_rejected():
    client = FakeModelClient(
        ModelIntent(intent="transfer_manager", confidence=0.99),
        ModelIntent(intent="transfer_manager", confidence=0.99),
    )
    service = AIIntentService(client=client)

    result = run_service(service)

    assert client.calls == 2
    assert result.decision_path == "fallback"
    assert result.use_fallback is True
    assert result.fallback_reason == "invalid_response_after_retry"


def test_low_confidence_model_result_uses_fallback():
    client = FakeModelClient(
        ModelIntent(intent="yes", confidence=0.4)
    )
    service = AIIntentService(client=client)

    result = run_service(service)

    assert result.decision_path == "fallback"
    assert result.fallback_reason == "below_confidence_threshold"
    assert result.use_fallback is True


def test_model_timeout_uses_rule_classifier_when_confident():
    class SlowClient:
        async def classify_intent(self, caller_text, intents):
            await asyncio.sleep(0.1)

    service = AIIntentService(
        client=SlowClient(),
        timeout_seconds=0.01,
    )

    result = run_service(
        service,
        caller_text="Haan bilkul",
    )

    assert result.intent == "yes"
    assert result.decision_path == "rules"
    assert result.fallback_reason == "model_timeout"
    assert result.use_fallback is False


def test_model_timeout_and_uncertain_rules_use_fallback():
    class SlowClient:
        async def classify_intent(self, caller_text, intents):
            await asyncio.sleep(0.1)

    service = AIIntentService(
        client=SlowClient(),
        timeout_seconds=0.01,
    )

    result = run_service(
        service,
        caller_text="The weather is nice today.",
    )

    assert result.decision_path == "fallback"
    assert result.use_fallback is True
    assert "rule_classifier_uncertain" in result.fallback_reason


def test_ollama_unavailable_uses_rule_classifier():
    client = FakeModelClient(
        OllamaUnavailableError("Ollama is offline")
    )
    service = AIIntentService(client=client)

    result = run_service(
        service,
        caller_text="Baad mein call karna",
    )

    assert result.intent == "callback"
    assert result.decision_path == "rules"
    assert result.fallback_reason == "model_unavailable"
    assert result.use_fallback is False


def test_ollama_timeout_exception_uses_rules():
    client = FakeModelClient(
        OllamaTimeoutError("Model timed out")
    )
    service = AIIntentService(client=client)

    result = run_service(
        service,
        caller_text="Nahi",
    )

    assert result.intent == "no"
    assert result.decision_path == "rules"
    assert result.fallback_reason == "model_timeout"


def test_cache_preserves_fallback_decision():
    client = FakeModelClient(
        InvalidModelResponse("Invalid JSON"),
        InvalidModelResponse("Still invalid"),
    )
    service = AIIntentService(client=client)

    first = run_service(service)
    second = run_service(service)

    assert first.use_fallback is True
    assert second.use_fallback is True
    assert second.decision_path == "cache"
    assert second.fallback_reason == "invalid_response_after_retry"
    assert client.calls == 2


def test_input_with_extra_whitespace_uses_same_cache_entry():
    client = FakeModelClient(
        ModelIntent(intent="yes", confidence=0.95)
    )
    service = AIIntentService(client=client)

    first = run_service(service, caller_text="Haan   bilkul")
    second = run_service(service, caller_text=" haan bilkul ")

    assert first.decision_path == "model"
    assert second.decision_path == "cache"
    assert client.calls == 1


def test_default_ai_service_timeout_is_ten_seconds():
    service = AIIntentService()

    assert service.timeout_seconds == 10.0
    assert service.client.timeout_seconds == 10.0


def test_custom_ai_service_timeout_is_shared_with_client():
    service = AIIntentService(timeout_seconds=12.5)

    assert service.timeout_seconds == 12.5
    assert service.client.timeout_seconds == 12.5
