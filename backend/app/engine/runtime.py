from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import perf_counter
from typing import Any
from uuid import uuid4

from app.core.flow_validator import validate_flow
from app.schemas.flow import (
    AIIntentNode,
    BranchNode,
    CollectNode,
    EndNode,
    FlowDefinition,
    FlowNode,
    PromptNode,
    TransferNode,
)
from app.services.rule_classifier import (
    IntentClassificationError,
    RuleClassification,
    classify_intent,
)


class FlowRuntimeError(Exception):
    """Raised when a flow cannot be executed safely."""


class CallerDisconnected(Exception):
    """Raised when the caller disconnects during input collection."""


@dataclass
class RuntimeEvent:
    event_type: str
    node_id: str
    data: dict[str, Any]
    timestamp: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )


@dataclass
class RuntimeSession:
    session_id: str
    flow: FlowDefinition
    current_node_id: str

    status: str = "running"
    variables: dict[str, Any] = field(default_factory=dict)
    collect_attempts: dict[str, int] = field(default_factory=dict)
    events: list[RuntimeEvent] = field(default_factory=list)

    steps_executed: int = 0
    end_reason: str | None = None
    transfer_queue: str | None = None

    started_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )
    ended_at: str | None = None

    @property
    def flow_id(self) -> str:
        return self.flow.flow_id

    @property
    def flow_version(self) -> int:
        return self.flow.version


InputProvider = Callable[
    [RuntimeSession, CollectNode],
    Awaitable[str | None],
]

EventSink = Callable[[RuntimeEvent], Awaitable[None]]

IntentClassifier = Callable[[str], RuleClassification]


class RuntimeEngine:
    """
    Generic data-driven IVR execution engine.

    The engine knows the supported node types, but does not contain
    flow-specific logic or hardcoded node identifiers.
    """

    def __init__(
        self,
        max_steps: int = 500,
        intent_classifier: IntentClassifier = classify_intent,
        ai_intent_service: Any | None = None,
    ) -> None:
        if max_steps < 1:
            raise ValueError("max_steps must be at least 1.")

        self.max_steps = max_steps
        self.intent_classifier = intent_classifier
        self.ai_intent_service = ai_intent_service

    def create_session(
        self,
        flow_data: FlowDefinition | dict[str, Any],
        session_id: str | None = None,
    ) -> RuntimeSession:
        """Validate a flow and create a session with its own version snapshot."""

        if isinstance(flow_data, FlowDefinition):
            flow = flow_data.model_copy(deep=True)
        else:
            flow = FlowDefinition.model_validate(flow_data)

        issues = validate_flow(flow)

        if issues:
            descriptions = "; ".join(
                issue.message for issue in issues
            )
            raise FlowRuntimeError(
                f"Cannot execute an invalid flow: {descriptions}"
            )

        return RuntimeSession(
            session_id=session_id or str(uuid4()),
            flow=flow,
            current_node_id=flow.start,
        )

    async def _record(
        self,
        session: RuntimeSession,
        event_type: str,
        node_id: str,
        data: dict[str, Any],
        event_sink: EventSink | None,
    ) -> None:
        event = RuntimeEvent(
            event_type=event_type,
            node_id=node_id,
            data=data,
        )

        session.events.append(event)

        if event_sink is not None:
            await event_sink(event)

    @staticmethod
    def _condition_matches(
        condition: Any,
        variables: dict[str, Any],
    ) -> bool:
        """Evaluate a branch condition without executing arbitrary code."""

        missing = object()
        actual = variables.get(condition.field, missing)

        if actual is missing:
            return False

        expected = condition.value
        operator = condition.operator

        try:
            if operator == "eq":
                return actual == expected

            if operator == "neq":
                return actual != expected

            if operator == "contains":
                if not isinstance(
                    actual,
                    (str, list, tuple, dict),
                ):
                    return False

                return expected in actual

            if operator == "gt":
                return actual > expected

            if operator == "gte":
                return actual >= expected

            if operator == "lt":
                return actual < expected

            if operator == "lte":
                return actual <= expected

        except (TypeError, ValueError):
            return False

        return False

    async def run(
        self,
        session: RuntimeSession,
        input_provider: InputProvider,
        event_sink: EventSink | None = None,
    ) -> RuntimeSession:
        """
        Execute the session until it ends, transfers, disconnects,
        fails, or encounters the maximum step safeguard.

        The input provider is called only when a collect node is reached.
        """

        if session.status != "running":
            return session

        while session.status == "running":

            if session.steps_executed >= self.max_steps:
                session.status = "failed"
                session.end_reason = "max_steps_exceeded"
                session.ended_at = datetime.now(
                    UTC
                ).isoformat()

                await self._record(
                    session,
                    "runtime_error",
                    session.current_node_id,
                    {
                        "reason": "max_steps_exceeded",
                        "max_steps": self.max_steps,
                    },
                    event_sink,
                )
                break

            node_id = session.current_node_id
            node: FlowNode = session.flow.nodes[node_id]

            session.steps_executed += 1

            # ---------------------------------------------------------
            # PROMPT NODE
            # ---------------------------------------------------------
            if isinstance(node, PromptNode):
                await self._record(
                    session,
                    "prompt",
                    node_id,
                    {"text": node.text},
                    event_sink,
                )

                session.current_node_id = node.next
                continue

            # ---------------------------------------------------------
            # COLLECT NODE
            # ---------------------------------------------------------
            if isinstance(node, CollectNode):
                attempts = session.collect_attempts.get(
                    node_id,
                    0,
                ) + 1

                maximum_attempts = node.max_retries + 1

                # Every visit to this collect node consumes an attempt.
                # This also bounds loops caused by an unclear AI intent.
                if attempts > maximum_attempts:
                    await self._record(
                        session,
                        "collect_exhausted",
                        node_id,
                        {
                            "attempts": maximum_attempts,
                            "max_retries": node.max_retries,
                            "next": node.no_input,
                        },
                        event_sink,
                    )

                    session.current_node_id = node.no_input
                    continue

                session.collect_attempts[node_id] = attempts

                await self._record(
                    session,
                    "collect_wait",
                    node_id,
                    {
                        "timeout_seconds": node.timeout_seconds,
                        "attempt": attempts,
                        "max_attempts": maximum_attempts,
                    },
                    event_sink,
                )

                caller_text: str | None = None
                failure_reason: str | None = None

                try:
                    caller_text = await asyncio.wait_for(
                        input_provider(session, node),
                        timeout=node.timeout_seconds,
                    )

                except TimeoutError:
                    failure_reason = "timeout"

                except CallerDisconnected:
                    session.status = "disconnected"
                    session.end_reason = "caller_disconnected"
                    session.ended_at = datetime.now(
                        UTC
                    ).isoformat()

                    await self._record(
                        session,
                        "caller_disconnected",
                        node_id,
                        {"reason": "caller_disconnected"},
                        event_sink,
                    )
                    break

                # Treat empty strings and whitespace as no input.
                if caller_text is None or not caller_text.strip():
                    if failure_reason is None:
                        failure_reason = "empty_input"

                    await self._record(
                        session,
                        "collect_no_input",
                        node_id,
                        {
                            "reason": failure_reason,
                            "attempt": attempts,
                        },
                        event_sink,
                    )

                    if attempts <= node.max_retries:
                        await self._record(
                            session,
                            "collect_retry",
                            node_id,
                            {
                                "next_attempt": attempts + 1,
                                "max_attempts": maximum_attempts,
                            },
                            event_sink,
                        )

                        session.current_node_id = node_id
                    else:
                        session.current_node_id = node.no_input

                    continue

                value = caller_text.strip()

                session.variables[node.save_as] = value
                session.variables["last_input"] = value

                await self._record(
                    session,
                    "caller_input",
                    node_id,
                    {
                        "input": value,
                        "saved_as": node.save_as,
                        "attempt": attempts,
                    },
                    event_sink,
                )

                session.current_node_id = node.next
                continue

            # ---------------------------------------------------------
            # AI INTENT NODE
            # ---------------------------------------------------------
            if isinstance(node, AIIntentNode):
                caller_text = str(
                    session.variables.get("last_input", "")
                )

                model_intent: str | None = None
                model_confidence: float | None = None
                model_latency_ms: float | None = None
                model_attempts = 0
                model_failures = 0
                invalid_model_responses = 0

                if self.ai_intent_service is not None:
                    decision = await self.ai_intent_service.classify(
                        caller_text=caller_text,
                        node_id=node_id,
                        intents=node.intents,
                        confidence_threshold=node.confidence_threshold,
                        flow_id=session.flow_id,
                        flow_version=session.flow_version,
                    )

                    intent = decision.intent
                    confidence = decision.confidence
                    decision_path = decision.decision_path
                    classification_reason = (
                        decision.classification_reason
                    )
                    fallback_reason = decision.fallback_reason
                    latency_ms = decision.latency_ms
                    use_fallback = decision.use_fallback

                    model_intent = decision.model_intent
                    model_confidence = decision.model_confidence
                    model_latency_ms = decision.model_latency_ms
                    model_attempts = decision.model_attempts
                    model_failures = decision.model_failures
                    invalid_model_responses = (
                        decision.invalid_model_responses
                    )

                else:
                    started = perf_counter()
                    fallback_reason: str | None = None

                    try:
                        result = self.intent_classifier(caller_text)

                        intent = result.intent
                        confidence = float(result.confidence)
                        classification_reason = result.reason

                        latency_ms = (
                            perf_counter() - started
                        ) * 1000

                    except IntentClassificationError:
                        intent = "unclear"
                        confidence = 0.0
                        classification_reason = "classifier_error"
                        fallback_reason = "classifier_error"

                        latency_ms = (
                            perf_counter() - started
                        ) * 1000

                    decision_path = "rules"
                    use_fallback = False

                # The runtime independently enforces the allowed intent
                # list and confidence threshold. A service or model cannot
                # directly select an arbitrary flow node.
                if (
                    not isinstance(intent, str)
                    or intent not in node.intents
                ):
                    fallback_reason = fallback_reason or (
                        "intent_not_allowed"
                    )
                    use_fallback = True

                if (
                    isinstance(confidence, bool)
                    or not isinstance(confidence, (int, float))
                    or not 0 <= confidence <= 1
                ):
                    fallback_reason = fallback_reason or (
                        "invalid_confidence"
                    )
                    confidence = 0.0
                    use_fallback = True

                if confidence < node.confidence_threshold:
                    fallback_reason = fallback_reason or (
                        "below_confidence_threshold"
                    )
                    use_fallback = True

                if use_fallback:
                    target = node.edges["fallback"]
                else:
                    target = node.edges[intent]

                if use_fallback and decision_path not in (
                    "cache",
                    "fallback",
                ):
                    decision_path = "fallback"

                await self._record(
                    session,
                    "ai_decision",
                    node_id,
                    {
                        "input": caller_text,
                        "intent": intent,
                        "confidence": confidence,
                        "threshold": node.confidence_threshold,
                        "decision_path": decision_path,
                        "use_fallback": use_fallback,
                        "classification_reason": classification_reason,
                        "fallback_reason": fallback_reason,
                        "latency_ms": round(latency_ms, 3),
                        "model_intent": model_intent,
                        "model_confidence": model_confidence,
                        "model_latency_ms": (
                            round(model_latency_ms, 3)
                            if model_latency_ms is not None
                            else None
                        ),
                        "model_attempts": model_attempts,
                        "model_failures": model_failures,
                        "invalid_model_responses": (
                            invalid_model_responses
                        ),
                        "target": target,
                    },
                    event_sink,
                )

                session.current_node_id = target
                continue

            # ---------------------------------------------------------
            # BRANCH NODE
            # ---------------------------------------------------------
            if isinstance(node, BranchNode):
                target = node.default
                matched_index: int | None = None

                for index, condition in enumerate(node.conditions):
                    if self._condition_matches(
                        condition,
                        session.variables,
                    ):
                        target = condition.target
                        matched_index = index
                        break

                await self._record(
                    session,
                    "branch_decision",
                    node_id,
                    {
                        "matched_condition_index": matched_index,
                        "target": target,
                    },
                    event_sink,
                )

                session.current_node_id = target
                continue

            # ---------------------------------------------------------
            # TRANSFER NODE
            # ---------------------------------------------------------
            if isinstance(node, TransferNode):
                session.status = "transferred"
                session.transfer_queue = node.queue_name
                session.ended_at = datetime.now(
                    UTC
                ).isoformat()

                await self._record(
                    session,
                    "transfer",
                    node_id,
                    {
                        "queue_name": node.queue_name,
                    },
                    event_sink,
                )
                break

            # ---------------------------------------------------------
            # END NODE
            # ---------------------------------------------------------
            if isinstance(node, EndNode):
                session.status = "ended"
                session.end_reason = node.reason
                session.ended_at = datetime.now(
                    UTC
                ).isoformat()

                await self._record(
                    session,
                    "ended",
                    node_id,
                    {"reason": node.reason},
                    event_sink,
                )
                break

            raise FlowRuntimeError(
                f"Unsupported node type at '{node_id}'."
            )

        return session
