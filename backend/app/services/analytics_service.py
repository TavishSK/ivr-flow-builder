from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from math import floor
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.db_models import (
    FlowRecord,
    FlowVersionRecord,
    SessionEventRecord,
    SessionRecord,
)


def percentile(values: list[float], percent: float) -> float | None:
    """Calculate a linearly interpolated percentile."""

    if not values:
        return None

    ordered = sorted(values)

    if len(ordered) == 1:
        return round(ordered[0], 3)

    position = (len(ordered) - 1) * percent / 100
    lower = floor(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower

    result = (
        ordered[lower] * (1 - weight)
        + ordered[upper] * weight
    )

    return round(result, 3)


def percentage(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0

    return round(numerator / denominator * 100, 2)


class FlowAnalyticsService:
    def __init__(self, database: Session) -> None:
        self.database = database

    def get_flow_analytics(
        self,
        flow_id: str,
    ) -> dict[str, Any] | None:
        flow = self.database.get(FlowRecord, flow_id)

        if flow is None:
            return None

        session_statement = (
            select(SessionRecord)
            .join(
                FlowVersionRecord,
                SessionRecord.flow_version_id == FlowVersionRecord.id,
            )
            .where(FlowVersionRecord.flow_id == flow_id)
            .order_by(SessionRecord.started_at.asc())
        )

        sessions = list(
            self.database.scalars(session_statement).all()
        )

        session_ids = [record.id for record in sessions]

        if session_ids:
            event_statement = (
                select(SessionEventRecord)
                .where(SessionEventRecord.session_id.in_(session_ids))
                .order_by(SessionEventRecord.id.asc())
            )

            events = list(
                self.database.scalars(event_statement).all()
            )
        else:
            events = []

        total_sessions = len(sessions)
        status_counts = Counter(
            record.status for record in sessions
        )

        known_statuses = (
            "created",
            "running",
            "ended",
            "transferred",
            "disconnected",
            "failed",
        )

        for session_status in known_statuses:
            status_counts.setdefault(session_status, 0)

        ended = status_counts["ended"]
        transferred = status_counts["transferred"]
        disconnected = status_counts["disconnected"]
        failed = status_counts["failed"]

        event_counts = Counter(
            event.event_type for event in events
        )

        caller_input_count = event_counts["caller_input"]

        ai_events = [
            event
            for event in events
            if event.event_type == "ai_decision"
        ]

        intent_counts: Counter[str] = Counter()
        decision_path_counts: Counter[str] = Counter()
        fallback_reason_counts: Counter[str] = Counter()

        confidence_values: list[float] = []
        decision_latency_values: list[float] = []
        model_latency_values: list[float] = []

        fallback_count = 0
        model_attempts = 0
        model_failures = 0
        invalid_model_responses = 0
        model_result_count = 0

        model_failure_prefixes = (
            "model_timeout",
            "model_unavailable",
            "invalid_response_after_retry",
        )

        for event in ai_events:
            data = event.event_data or {}

            intent = data.get("intent")
            decision_path = data.get("decision_path")
            fallback_reason = data.get("fallback_reason")

            if isinstance(intent, str):
                intent_counts[intent] += 1

            if isinstance(decision_path, str):
                decision_path_counts[decision_path] += 1
            else:
                decision_path_counts["unknown"] += 1

            if data.get("use_fallback") is True or (
                "use_fallback" not in data
                and decision_path == "fallback"
            ):
                fallback_count += 1

            if isinstance(fallback_reason, str):
                fallback_reason_counts[fallback_reason] += 1

            confidence = data.get("confidence")

            if (
                isinstance(confidence, (int, float))
                and not isinstance(confidence, bool)
            ):
                confidence_values.append(float(confidence))

            latency = data.get("latency_ms")

            if (
                isinstance(latency, (int, float))
                and not isinstance(latency, bool)
                and latency >= 0
            ):
                decision_latency_values.append(float(latency))

            model_latency = data.get("model_latency_ms")

            if (
                isinstance(model_latency, (int, float))
                and not isinstance(model_latency, bool)
                and model_latency >= 0
            ):
                model_latency_values.append(float(model_latency))

            model_intent = data.get("model_intent")

            if isinstance(model_intent, str):
                model_result_count += 1

            attempts = data.get("model_attempts", 0)
            failures = data.get("model_failures", 0)
            invalid_responses = data.get(
                "invalid_model_responses",
                0,
            )

            if isinstance(attempts, int) and not isinstance(attempts, bool):
                model_attempts += max(0, attempts)

            if isinstance(failures, int) and not isinstance(failures, bool):
                model_failures += max(0, failures)
            elif (
                isinstance(fallback_reason, str)
                and fallback_reason.startswith(model_failure_prefixes)
            ):
                model_failures += 1

            if (
                isinstance(invalid_responses, int)
                and not isinstance(invalid_responses, bool)
            ):
                invalid_model_responses += max(
                    0,
                    invalid_responses,
                )

        return {
            "flow_id": flow.id,
            "flow_name": flow.name,
            "generated_at": datetime.now(UTC).isoformat(),
            "sessions": {
                "total": total_sessions,
                "by_status": dict(status_counts),
                "completion_rate_percent": percentage(
                    ended,
                    total_sessions,
                ),
                "transfer_rate_percent": percentage(
                    transferred,
                    total_sessions,
                ),
                "disconnect_rate_percent": percentage(
                    disconnected,
                    total_sessions,
                ),
                "failure_rate_percent": percentage(
                    failed,
                    total_sessions,
                ),
            },
            "events": {
                "total": len(events),
                "by_type": dict(event_counts),
                "caller_input_count": caller_input_count,
            },
            "ai": {
                "decision_count": len(ai_events),
                "intent_counts": dict(intent_counts),
                "decision_path_counts": dict(decision_path_counts),
                "fallback_count": fallback_count,
                "fallback_rate_percent": percentage(
                    fallback_count,
                    len(ai_events),
                ),
                "fallback_reason_counts": dict(
                    fallback_reason_counts
                ),
                "average_confidence": (
                    round(
                        sum(confidence_values) / len(confidence_values),
                        4,
                    )
                    if confidence_values
                    else None
                ),
                "model_result_count": model_result_count,
                "model_attempts": model_attempts,
                "model_failures": model_failures,
                "invalid_model_responses": invalid_model_responses,
                "decision_latency_ms": {
                    "count": len(decision_latency_values),
                    "p50": percentile(decision_latency_values, 50),
                    "p95": percentile(decision_latency_values, 95),
                },
                "model_latency_ms": {
                    "count": len(model_latency_values),
                    "p50": percentile(model_latency_values, 50),
                    "p95": percentile(model_latency_values, 95),
                },
            },
        }
