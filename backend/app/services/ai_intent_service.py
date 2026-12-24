from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass, replace
from time import monotonic, perf_counter
from typing import Any

from app.services.ollama_client import (
    InvalidModelResponse,
    ModelIntent,
    OllamaClient,
    OllamaTimeoutError,
    OllamaUnavailableError,
)
from app.services.rule_classifier import classify_intent


@dataclass(frozen=True)
class AIIntentDecision:
    intent: str
    confidence: float
    decision_path: str
    latency_ms: float
    fallback_reason: str | None = None
    classification_reason: str | None = None
    use_fallback: bool = False
    model_intent: str | None = None
    model_confidence: float | None = None
    model_latency_ms: float | None = None
    model_attempts: int = 0
    model_failures: int = 0
    invalid_model_responses: int = 0


@dataclass(frozen=True)
class CacheEntry:
    expires_at: float
    decision: AIIntentDecision


class AIIntentService:
    """
    Fault-tolerant local AI intent classification.

    Invalid model output is retried once. Timeout and Ollama
    unavailability use the deterministic rule-based classifier.
    Uncertain classifications select the flow's fallback edge.
    """

    def __init__(
        self,
        client: Any | None = None,
        timeout_seconds: float = 10.0,
        cache_ttl_seconds: float = 120.0,
        cache_max_entries: int = 1000,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive.")

        if cache_ttl_seconds <= 0:
            raise ValueError("cache_ttl_seconds must be positive.")

        if cache_max_entries < 1:
            raise ValueError("cache_max_entries must be positive.")

        self.client = client or OllamaClient(
            timeout_seconds=timeout_seconds
        )
        self.timeout_seconds = timeout_seconds
        self.cache_ttl_seconds = cache_ttl_seconds
        self.cache_max_entries = cache_max_entries

        self._cache: OrderedDict[
            tuple[Any, ...],
            CacheEntry,
        ] = OrderedDict()

    @staticmethod
    def _normalise(text: str) -> str:
        return " ".join(text.casefold().strip().split())

    def _cache_key(
        self,
        caller_text: str,
        node_id: str,
        intents: list[str],
        confidence_threshold: float,
        flow_id: str | None,
        flow_version: int | None,
    ) -> tuple[Any, ...]:
        return (
            flow_id,
            flow_version,
            node_id,
            self._normalise(caller_text),
            tuple(sorted(intents)),
            confidence_threshold,
        )

    def _read_cache(
        self,
        key: tuple[Any, ...],
    ) -> AIIntentDecision | None:
        entry = self._cache.get(key)

        if entry is None:
            return None

        if entry.expires_at <= monotonic():
            del self._cache[key]
            return None

        self._cache.move_to_end(key)

        return replace(
            entry.decision,
            decision_path="cache",
            latency_ms=0.0,
            model_latency_ms=None,
            model_attempts=0,
            model_failures=0,
            invalid_model_responses=0,
        )

    def _write_cache(
        self,
        key: tuple[Any, ...],
        decision: AIIntentDecision,
    ) -> None:
        now = monotonic()

        expired_keys = [
            cache_key
            for cache_key, entry in self._cache.items()
            if entry.expires_at <= now
        ]

        for cache_key in expired_keys:
            del self._cache[cache_key]

        self._cache[key] = CacheEntry(
            expires_at=now + self.cache_ttl_seconds,
            decision=decision,
        )

        self._cache.move_to_end(key)

        while len(self._cache) > self.cache_max_entries:
            self._cache.popitem(last=False)

    def _rule_fallback(
        self,
        caller_text: str,
        allowed_intents: list[str],
        confidence_threshold: float,
        reason: str,
        latency_ms: float,
    ) -> AIIntentDecision:
        result = classify_intent(caller_text)

        approved = (
            result.intent in allowed_intents
            and result.confidence >= confidence_threshold
        )

        if approved:
            return AIIntentDecision(
                intent=result.intent,
                confidence=result.confidence,
                decision_path="rules",
                latency_ms=latency_ms,
                fallback_reason=reason,
                classification_reason=result.reason,
                use_fallback=False,
            )

        return AIIntentDecision(
            intent=result.intent,
            confidence=result.confidence,
            decision_path="fallback",
            latency_ms=latency_ms,
            fallback_reason=f"{reason}_rule_classifier_uncertain",
            classification_reason=result.reason,
            use_fallback=True,
        )

    async def classify(
        self,
        caller_text: str,
        node_id: str,
        intents: list[str],
        confidence_threshold: float,
        flow_id: str | None = None,
        flow_version: int | None = None,
    ) -> AIIntentDecision:
        if not intents:
            raise ValueError("Allowed intents cannot be empty.")

        if not 0 <= confidence_threshold <= 1:
            raise ValueError("Confidence threshold must be between 0 and 1.")

        key = self._cache_key(
            caller_text,
            node_id,
            intents,
            confidence_threshold,
            flow_id,
            flow_version,
        )

        cached = self._read_cache(key)

        if cached is not None:
            return cached

        started = perf_counter()
        model_attempts = 0
        model_failures = 0
        invalid_model_responses = 0

        def model_error_fallback(reason: str) -> AIIntentDecision:
            elapsed_ms = (perf_counter() - started) * 1000

            decision = self._rule_fallback(
                caller_text,
                intents,
                confidence_threshold,
                reason,
                elapsed_ms,
            )

            return replace(
                decision,
                model_latency_ms=elapsed_ms,
                model_attempts=model_attempts,
                model_failures=model_failures,
                invalid_model_responses=invalid_model_responses,
            )

        # Invalid structured output and unknown intents get one retry.
        for attempt in range(2):
            model_attempts += 1

            try:
                model_result: ModelIntent = await asyncio.wait_for(
                    self.client.classify_intent(
                        caller_text,
                        intents,
                    ),
                    timeout=self.timeout_seconds,
                )

            except TimeoutError:
                model_failures += 1
                decision = model_error_fallback("model_timeout")
                self._write_cache(key, decision)
                return decision

            except OllamaTimeoutError:
                model_failures += 1
                decision = model_error_fallback("model_timeout")
                self._write_cache(key, decision)
                return decision

            except OllamaUnavailableError:
                model_failures += 1
                decision = model_error_fallback("model_unavailable")
                self._write_cache(key, decision)
                return decision

            except InvalidModelResponse:
                model_failures += 1
                invalid_model_responses += 1

                if attempt == 0:
                    continue

                elapsed_ms = (perf_counter() - started) * 1000

                decision = AIIntentDecision(
                    intent="unclear",
                    confidence=0.0,
                    decision_path="fallback",
                    latency_ms=elapsed_ms,
                    fallback_reason="invalid_response_after_retry",
                    classification_reason="model_output_invalid",
                    use_fallback=True,
                    model_latency_ms=elapsed_ms,
                    model_attempts=model_attempts,
                    model_failures=model_failures,
                    invalid_model_responses=invalid_model_responses,
                )

                self._write_cache(key, decision)
                return decision

            # Validate again at the service boundary. Never trust a client.
            if (
                not isinstance(model_result.intent, str)
                or model_result.intent not in intents
                or isinstance(model_result.confidence, bool)
                or not isinstance(model_result.confidence, (int, float))
                or not 0 <= model_result.confidence <= 1
            ):
                model_failures += 1
                invalid_model_responses += 1

                if attempt == 0:
                    continue

                elapsed_ms = (perf_counter() - started) * 1000

                decision = AIIntentDecision(
                    intent="unclear",
                    confidence=0.0,
                    decision_path="fallback",
                    latency_ms=elapsed_ms,
                    fallback_reason="invalid_response_after_retry",
                    classification_reason="model_output_not_allowed",
                    use_fallback=True,
                    model_latency_ms=elapsed_ms,
                    model_attempts=model_attempts,
                    model_failures=model_failures,
                    invalid_model_responses=invalid_model_responses,
                )

                self._write_cache(key, decision)
                return decision

            latency_ms = (perf_counter() - started) * 1000

            if model_result.confidence < confidence_threshold:
                decision = AIIntentDecision(
                    intent=model_result.intent,
                    confidence=model_result.confidence,
                    decision_path="fallback",
                    latency_ms=latency_ms,
                    fallback_reason="below_confidence_threshold",
                    classification_reason="model_confidence_too_low",
                    use_fallback=True,
                    model_intent=model_result.intent,
                    model_confidence=float(model_result.confidence),
                    model_latency_ms=latency_ms,
                    model_attempts=model_attempts,
                    model_failures=model_failures,
                    invalid_model_responses=invalid_model_responses,
                )
            else:
                decision = AIIntentDecision(
                    intent=model_result.intent,
                    confidence=model_result.confidence,
                    decision_path="model",
                    latency_ms=latency_ms,
                    classification_reason="valid_model_response",
                    use_fallback=False,
                    model_intent=model_result.intent,
                    model_confidence=float(model_result.confidence),
                    model_latency_ms=latency_ms,
                    model_attempts=model_attempts,
                    model_failures=model_failures,
                    invalid_model_responses=invalid_model_responses,
                )

            self._write_cache(key, decision)
            return decision

        # Defensive guard. The two-attempt loop should always return.
        raise RuntimeError("AI intent classification ended unexpectedly.")
