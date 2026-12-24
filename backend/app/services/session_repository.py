from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.flow_validator import validate_flow
from app.engine.runtime import RuntimeEvent, RuntimeSession
from app.models.db_models import (
    FlowRecord,
    FlowVersionRecord,
    SessionEventRecord,
    SessionRecord,
)
from app.schemas.flow import FlowDefinition


class SessionRepository:
    def __init__(self, database: Session) -> None:
        self.database = database

    @staticmethod
    def _build_event_record(
        session_id: str,
        event: RuntimeEvent,
    ) -> SessionEventRecord:
        data = event.data

        return SessionEventRecord(
            session_id=session_id,
            node_id=event.node_id,
            event_type=event.event_type,
            caller_input=data.get("input"),
            intent=data.get("intent"),
            confidence=data.get("confidence"),
            decision_path=data.get("decision_path"),
            latency_ms=data.get("latency_ms"),
            fallback_reason=data.get("fallback_reason"),
            event_data=data,
            created_at=event.timestamp,
        )

    @staticmethod
    def _copy_runtime_state(
        record: SessionRecord,
        session: RuntimeSession,
    ) -> None:
        record.status = session.status
        record.current_node_id = session.current_node_id
        record.session_variables = dict(session.variables)
        record.retry_state = dict(session.collect_attempts)
        record.ended_at = session.ended_at

    def create_flow_version(
        self,
        flow_data: FlowDefinition | dict[str, Any],
        name: str | None = None,
        description: str | None = None,
        is_published: bool = False,
    ) -> int:
        flow = (
            flow_data
            if isinstance(flow_data, FlowDefinition)
            else FlowDefinition.model_validate(flow_data)
        )

        issues = validate_flow(flow)

        if issues:
            raise ValueError(
                "Invalid flow: "
                + "; ".join(issue.message for issue in issues)
            )

        flow_record = self.database.get(
            FlowRecord,
            flow.flow_id,
        )

        if flow_record is None:
            flow_record = FlowRecord(
                id=flow.flow_id,
                name=name or flow.flow_id,
                description=description,
            )
            self.database.add(flow_record)
            self.database.flush()
        else:
            if name is not None:
                flow_record.name = name

            if description is not None:
                flow_record.description = description

        existing = self.database.scalar(
            select(FlowVersionRecord).where(
                FlowVersionRecord.flow_id == flow.flow_id,
                FlowVersionRecord.version_number == flow.version,
            )
        )

        if existing is not None:
            raise ValueError(
                f"Flow '{flow.flow_id}' version "
                f"{flow.version} already exists."
            )

        version_record = FlowVersionRecord(
            flow_id=flow.flow_id,
            version_number=flow.version,
            flow_json=flow.model_dump(mode="json"),
            is_published=is_published,
        )

        self.database.add(version_record)
        self.database.flush()
        version_id = version_record.id
        self.database.commit()

        return version_id

    def create_session(
        self,
        session: RuntimeSession,
        flow_version_id: int,
    ) -> None:
        record = SessionRecord(
            id=session.session_id,
            flow_version_id=flow_version_id,
            status=session.status,
            current_node_id=session.current_node_id,
            session_variables=dict(session.variables),
            retry_state=dict(session.collect_attempts),
            started_at=session.started_at,
            ended_at=session.ended_at,
        )

        self.database.add(record)
        self.database.commit()

    def start_session(self, session_id: str) -> bool:
        """Atomically claim a newly created session for one WebSocket."""

        result = self.database.execute(
            update(SessionRecord)
            .where(
                SessionRecord.id == session_id,
                SessionRecord.status == "created",
            )
            .values(status="running")
        )

        self.database.commit()

        return result.rowcount == 1

    def append_event(
        self,
        session_id: str,
        event: RuntimeEvent,
    ) -> int:
        record = self._build_event_record(session_id, event)

        self.database.add(record)
        self.database.commit()

        return record.id

    def record_event(
        self,
        session: RuntimeSession,
        event: RuntimeEvent,
    ) -> int:
        """
        Persist an event and the corresponding session snapshot
        in the same database transaction.
        """

        session_record = self.database.get(
            SessionRecord,
            session.session_id,
        )

        if session_record is None:
            raise KeyError(
                f"Session '{session.session_id}' does not exist."
            )

        event_record = self._build_event_record(
            session.session_id,
            event,
        )

        self.database.add(event_record)
        self._copy_runtime_state(session_record, session)
        self.database.commit()

        return event_record.id

    def update_session(
        self,
        session: RuntimeSession,
    ) -> None:
        record = self.database.get(
            SessionRecord,
            session.session_id,
        )

        if record is None:
            raise KeyError(
                f"Session '{session.session_id}' does not exist."
            )

        self._copy_runtime_state(record, session)
        self.database.commit()

    def get_session(
        self,
        session_id: str,
    ) -> SessionRecord | None:
        return self.database.get(SessionRecord, session_id)

    def count_sessions(self) -> int:
        return self.database.scalar(
            select(func.count()).select_from(SessionRecord)
        ) or 0

    def list_sessions(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> list[SessionRecord]:
        statement = (
            select(SessionRecord)
            .order_by(SessionRecord.started_at.desc())
            .limit(max(1, min(limit, 100)))
            .offset(max(0, offset))
        )

        return list(self.database.scalars(statement).all())

    def count_events(self, session_id: str) -> int:
        return self.database.scalar(
            select(func.count())
            .select_from(SessionEventRecord)
            .where(SessionEventRecord.session_id == session_id)
        ) or 0

    def list_events(
        self,
        session_id: str,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[SessionEventRecord]:
        statement = (
            select(SessionEventRecord)
            .where(SessionEventRecord.session_id == session_id)
            .order_by(SessionEventRecord.id.asc())
            .offset(max(0, offset))
        )

        if limit is not None:
            statement = statement.limit(max(1, min(limit, 100)))

        return list(self.database.scalars(statement).all())

    def get_flow_version(
        self,
        version_id: int,
    ) -> FlowVersionRecord | None:
        return self.database.get(
            FlowVersionRecord,
            version_id,
        )
