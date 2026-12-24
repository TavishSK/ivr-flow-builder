import asyncio
from collections import Counter

from app.services.ai_intent_service import AIIntentService
from app.services.ollama_client import ModelIntent
from scripts.evaluate_ai import (
    classification_metrics,
    load_dataset,
    percentile,
)


def test_evaluation_dataset_has_60_balanced_unique_samples():
    dataset = load_dataset()
    samples = dataset["samples"]

    assert len(samples) == 60
    assert len({sample["id"] for sample in samples}) == 60

    distribution = Counter(
        sample["label"] for sample in samples
    )

    assert distribution == {
        "yes": 15,
        "no": 15,
        "callback": 15,
        "unclear": 15,
    }


def test_evaluation_dataset_has_non_empty_text():
    dataset = load_dataset()

    assert all(
        isinstance(sample["text"], str)
        and sample["text"].strip()
        for sample in dataset["samples"]
    )


def test_percentile_interpolates_values():
    assert percentile([10.0, 20.0, 30.0], 50) == 20.0
    assert percentile([10.0, 20.0, 30.0], 95) == 29.0


def test_percentile_handles_empty_and_single_value():
    assert percentile([], 50) is None
    assert percentile([7.12345], 95) == 7.123


def test_unclassified_prediction_counts_as_incorrect():
    samples = [
        {"label": "yes", "prediction": "yes"},
        {"label": "no", "prediction": None},
        {"label": "callback", "prediction": "no"},
    ]

    metrics = classification_metrics(
        samples,
        "prediction",
    )

    assert metrics["correct"] == 1
    assert metrics["incorrect"] == 2
    assert metrics["total"] == 3
    assert metrics["accuracy_percent"] == 33.33
    assert metrics["classified"] == 2


def test_ai_service_preserves_raw_model_result():
    class FakeClient:
        async def classify_intent(self, caller_text, intents):
            return ModelIntent(
                intent="yes",
                confidence=0.95,
            )

    service = AIIntentService(
        client=FakeClient(),
    )

    decision = asyncio.run(
        service.classify(
            caller_text="Yes, I agree.",
            node_id="evaluation",
            intents=["yes", "no", "callback", "unclear"],
            confidence_threshold=0.7,
            flow_id="test",
            flow_version=1,
        )
    )

    assert decision.model_intent == "yes"
    assert decision.model_confidence == 0.95
    assert decision.model_latency_ms is not None
    assert decision.model_attempts == 1
    assert decision.model_failures == 0
    assert decision.invalid_model_responses == 0
    assert decision.use_fallback is False


def test_low_confidence_preserves_model_only_prediction():
    class FakeClient:
        async def classify_intent(self, caller_text, intents):
            return ModelIntent(
                intent="yes",
                confidence=0.3,
            )

    service = AIIntentService(
        client=FakeClient(),
    )

    decision = asyncio.run(
        service.classify(
            caller_text="Maybe, I need to think.",
            node_id="evaluation",
            intents=["yes", "no", "callback", "unclear"],
            confidence_threshold=0.7,
            flow_id="test",
            flow_version=1,
        )
    )

    assert decision.model_intent == "yes"
    assert decision.model_confidence == 0.3
    assert decision.use_fallback is True
    assert decision.fallback_reason == "below_confidence_threshold"


def test_model_timeout_records_failure_and_rule_fallback():
    class SlowClient:
        async def classify_intent(self, caller_text, intents):
            import asyncio
            await asyncio.sleep(0.1)

    service = AIIntentService(
        client=SlowClient(),
        timeout_seconds=0.01,
    )

    decision = asyncio.run(
        service.classify(
            caller_text="Haan bilkul",
            node_id="evaluation",
            intents=["yes", "no", "callback", "unclear"],
            confidence_threshold=0.7,
            flow_id="test",
            flow_version=1,
        )
    )

    assert decision.intent == "yes"
    assert decision.decision_path == "rules"
    assert decision.use_fallback is False
    assert decision.fallback_reason == "model_timeout"
    assert decision.model_attempts == 1
    assert decision.model_failures == 1
    assert decision.model_latency_ms is not None


def test_metrics_support_expected_field_in_evaluation_results():
    samples = [
        {"expected": "yes", "prediction": "yes"},
        {"expected": "no", "prediction": None},
    ]

    metrics = classification_metrics(
        samples,
        "prediction",
    )

    assert metrics["correct"] == 1
    assert metrics["incorrect"] == 1
    assert metrics["accuracy_percent"] == 50.0
