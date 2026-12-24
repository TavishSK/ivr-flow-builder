from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utc_timestamp() -> str:
    return datetime.now(UTC).isoformat()


class FlowRecord(Base):
    __tablename__ = "flows"

    id: Mapped[str] = mapped_column(
        String(128),
        primary_key=True,
    )
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    created_at: Mapped[str] = mapped_column(
        String(40),
        default=utc_timestamp,
        nullable=False,
    )
    updated_at: Mapped[str] = mapped_column(
        String(40),
        default=utc_timestamp,
        nullable=False,
    )


class FlowVersionRecord(Base):
    __tablename__ = "flow_versions"

    __table_args__ = (
        UniqueConstraint(
            "flow_id",
            "version_number",
            name="uq_flow_version_number",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    flow_id: Mapped[str] = mapped_column(
        ForeignKey("flows.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    flow_json: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
    )
    is_published: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    created_at: Mapped[str] = mapped_column(
        String(40),
        default=utc_timestamp,
        nullable=False,
    )


class SessionRecord(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(
        String(128),
        primary_key=True,
    )
    flow_version_id: Mapped[int] = mapped_column(
        ForeignKey("flow_versions.id"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        default="running",
        nullable=False,
    )
    current_node_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )
    session_variables: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    retry_state: Mapped[dict[str, int]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    started_at: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )
    ended_at: Mapped[str | None] = mapped_column(
        String(40),
        nullable=True,
    )


class SessionEventRecord(Base):
    __tablename__ = "session_events"

    __table_args__ = (
        Index(
            "ix_session_events_session_id_id",
            "session_id",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    session_id: Mapped[str] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    node_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    caller_input: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    intent: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )
    confidence: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    decision_path: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    latency_ms: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    fallback_reason: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    event_data: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    created_at: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )


class UserRecord(Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(
        String(254),
        primary_key=True,
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    created_at: Mapped[str] = mapped_column(
        String(40),
        default=utc_timestamp,
        nullable=False,
    )
