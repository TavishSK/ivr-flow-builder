from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    WebSocket,
)
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import decode_access_token
from app.engine.runtime import (
    CallerDisconnected,
    FlowRuntimeError,
    RuntimeEngine,
    RuntimeEvent,
    RuntimeSession,
)
from app.models.db_models import UserRecord
from app.schemas.session_api import SessionCreateRequest
from app.services.flow_repository import FlowRepository
from app.services.session_repository import SessionRepository

router = APIRouter(
    prefix="/api/sessions",
    tags=["Session Management"],
)

DatabaseDependency = Annotated[Session, Depends(get_db)]


def _session_summary(record: Any) -> dict[str, Any]:
    return {
        "session_id": record.id,
        "flow_version_id": record.flow_version_id,
        "status": record.status,
        "current_node_id": record.current_node_id,
        "variables": record.session_variables,
        "retry_state": record.retry_state,
        "started_at": record.started_at,
        "ended_at": record.ended_at,
    }


def _event_response(record: Any) -> dict[str, Any]:
    return {
        "id": record.id,
        "session_id": record.session_id,
        "node_id": record.node_id,
        "event_type": record.event_type,
        "data": record.event_data,
        "created_at": record.created_at,
    }


async def _safe_send(
    websocket: WebSocket,
    message: dict[str, Any],
) -> bool:
    try:
        await websocket.send_json(message)
        return True
    except (WebSocketDisconnect, RuntimeError):
        return False


async def _safe_close(
    websocket: WebSocket,
    code: int,
    reason: str,
) -> None:
    try:
        await websocket.close(
            code=code,
            reason=reason,
        )
    except (WebSocketDisconnect, RuntimeError):
        pass


async def _authenticate_websocket(
    websocket: WebSocket,
    database: Session,
) -> bool:
    """
    Authenticate using the first WebSocket message.

    Expected message:
        {"type": "auth", "token": "<JWT>"}
    """

    await websocket.accept()

    try:
        message = await asyncio.wait_for(
            websocket.receive_json(),
            timeout=10,
        )
    except (TimeoutError, WebSocketDisconnect, ValueError, RuntimeError):
        await _safe_close(
            websocket,
            4401,
            "Authentication required.",
        )
        return False

    if (
        not isinstance(message, dict)
        or message.get("type") != "auth"
        or not isinstance(message.get("token"), str)
    ):
        await _safe_close(
            websocket,
            4401,
            "A valid authentication message is required.",
        )
        return False

    try:
        payload = decode_access_token(
            message["token"],
            websocket.app.state.token_secret,
        )
    except ValueError:
        await _safe_close(
            websocket,
            4401,
            "Invalid or expired access token.",
        )
        return False

    user = database.get(UserRecord, payload["sub"])

    if user is None:
        await _safe_close(
            websocket,
            4401,
            "Authenticated user does not exist.",
        )
        return False

    return True


@router.post(
    "",
    status_code=201,
)
def create_session(
    body: SessionCreateRequest,
    database: DatabaseDependency,
    user: Annotated[UserRecord, Depends(get_current_user)],
) -> dict[str, Any]:
    flow_repository = FlowRepository(database)

    version = flow_repository.get_version(
        body.flow_id,
        body.version,
    )

    if version is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Flow '{body.flow_id}' version "
                f"{body.version} does not exist."
            ),
        )

    try:
        runtime_session = RuntimeEngine().create_session(
            version.flow_json,
        )
    except (FlowRuntimeError, ValidationError) as error:
        raise HTTPException(
            status_code=422,
            detail="The saved flow version cannot be executed.",
        ) from error

    # A new session must be claimed by a WebSocket before execution.
    runtime_session.status = "created"

    repository = SessionRepository(database)
    repository.create_session(
        runtime_session,
        flow_version_id=version.id,
    )

    return {
        "message": "Session created successfully.",
        "session_id": runtime_session.session_id,
        "flow_id": body.flow_id,
        "flow_version": body.version,
        "flow_version_id": version.id,
        "status": "created",
        "websocket_path": (
            f"/api/sessions/{runtime_session.session_id}/ws"
        ),
    }


@router.get("")
def list_sessions(
    database: DatabaseDependency,
    user: Annotated[UserRecord, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    repository = SessionRepository(database)

    records = repository.list_sessions(
        limit=limit,
        offset=offset,
    )

    return {
        "items": [
            _session_summary(record)
            for record in records
        ],
        "total": repository.count_sessions(),
        "limit": limit,
        "offset": offset,
    }


@router.get("/{session_id}/events")
def get_session_events(
    session_id: str,
    database: DatabaseDependency,
    user: Annotated[UserRecord, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    repository = SessionRepository(database)

    if repository.get_session(session_id) is None:
        raise HTTPException(
            status_code=404,
            detail=f"Session '{session_id}' does not exist.",
        )

    records = repository.list_events(
        session_id,
        limit=limit,
        offset=offset,
    )

    return {
        "items": [
            _event_response(record)
            for record in records
        ],
        "total": repository.count_events(session_id),
        "limit": limit,
        "offset": offset,
    }


@router.get("/{session_id}")
def get_session(
    session_id: str,
    database: DatabaseDependency,
    user: Annotated[UserRecord, Depends(get_current_user)],
) -> dict[str, Any]:
    repository = SessionRepository(database)
    record = repository.get_session(session_id)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Session '{session_id}' does not exist.",
        )

    version = repository.get_flow_version(
        record.flow_version_id,
    )

    return {
        **_session_summary(record),
        "flow_id": version.flow_id if version else None,
        "flow_version": (
            version.version_number if version else None
        ),
    }


@router.websocket("/{session_id}/ws")
async def run_session_websocket(
    websocket: WebSocket,
    session_id: str,
    database: DatabaseDependency,
) -> None:
    authenticated = await _authenticate_websocket(
        websocket,
        database,
    )

    if not authenticated:
        return

    repository = SessionRepository(database)
    record = repository.get_session(session_id)

    if record is None:
        await _safe_send(
            websocket,
            {
                "type": "error",
                "code": "session_not_found",
                "message": "The requested session does not exist.",
            },
        )
        await _safe_close(
            websocket,
            4404,
            "Session not found.",
        )
        return

    if record.status != "created":
        await _safe_send(
            websocket,
            {
                "type": "error",
                "code": "session_already_started",
                "message": (
                    "This session has already been started "
                    "or is no longer available."
                ),
            },
        )
        await _safe_close(
            websocket,
            4409,
            "Session already started.",
        )
        return

    version = repository.get_flow_version(
        record.flow_version_id,
    )

    if version is None:
        await _safe_close(
            websocket,
            4404,
            "The saved flow version does not exist.",
        )
        return

    runtime_engine: RuntimeEngine = (
        websocket.app.state.runtime_engine
    )

    try:
        runtime_session: RuntimeSession = (
            runtime_engine.create_session(
                version.flow_json,
                session_id=session_id,
            )
        )
    except (FlowRuntimeError, ValidationError):
        await _safe_close(
            websocket,
            4400,
            "The saved flow version is invalid.",
        )
        return

    runtime_session.variables = dict(
        record.session_variables
    )
    runtime_session.collect_attempts = dict(
        record.retry_state
    )
    runtime_session.started_at = record.started_at
    runtime_session.status = "running"

    # Only one WebSocket may claim a newly created session.
    if not repository.start_session(session_id):
        await _safe_close(
            websocket,
            4409,
            "Session already started.",
        )
        return

    await _safe_send(
        websocket,
        {
            "type": "authenticated",
            "session_id": session_id,
        },
    )

    await _safe_send(
        websocket,
        {
            "type": "session_started",
            "session_id": session_id,
            "flow_id": runtime_session.flow_id,
            "flow_version": runtime_session.flow_version,
            "start_node": runtime_session.current_node_id,
        },
    )

    async def event_sink(event: RuntimeEvent) -> None:
        # Persist the event and state before streaming it to the client.
        repository.record_event(
            runtime_session,
            event,
        )

        await _safe_send(
            websocket,
            {
                "type": "runtime_event",
                "session_id": session_id,
                "event": {
                    "event_type": event.event_type,
                    "node_id": event.node_id,
                    "data": event.data,
                    "timestamp": event.timestamp,
                },
            },
        )

    async def input_provider(
        session: RuntimeSession,
        node: Any,
    ) -> str | None:
        node_id = session.current_node_id
        attempt = session.collect_attempts.get(
            node_id,
            1,
        )

        sent = await _safe_send(
            websocket,
            {
                "type": "input_required",
                "session_id": session_id,
                "node_id": node_id,
                "timeout_seconds": node.timeout_seconds,
                "attempt": attempt,
                "max_attempts": node.max_retries + 1,
                "save_as": node.save_as,
            },
        )

        if not sent:
            raise CallerDisconnected()

        while True:
            try:
                message = await websocket.receive_json()
            except WebSocketDisconnect:
                raise CallerDisconnected() from None
            except ValueError:
                await _safe_send(
                    websocket,
                    {
                        "type": "protocol_error",
                        "message": "Send a valid JSON message.",
                    },
                )
                continue

            if not isinstance(message, dict):
                await _safe_send(
                    websocket,
                    {
                        "type": "protocol_error",
                        "message": "A JSON object is required.",
                    },
                )
                continue

            message_type = message.get("type")

            if message_type == "ping":
                await _safe_send(
                    websocket,
                    {"type": "pong"},
                )
                continue

            if message_type == "disconnect":
                raise CallerDisconnected()

            if message_type != "input":
                await _safe_send(
                    websocket,
                    {
                        "type": "protocol_error",
                        "message": (
                            "Expected an 'input', 'ping', "
                            "or 'disconnect' message."
                        ),
                    },
                )
                continue

            caller_text = message.get("text")

            if not isinstance(caller_text, str):
                await _safe_send(
                    websocket,
                    {
                        "type": "protocol_error",
                        "message": "The input text must be a string.",
                    },
                )
                continue

            if len(caller_text) > 4096:
                await _safe_send(
                    websocket,
                    {
                        "type": "protocol_error",
                        "message": (
                            "Input cannot exceed 4096 characters."
                        ),
                    },
                )
                continue

            return caller_text

    try:
        result = await runtime_engine.run(
            runtime_session,
            input_provider,
            event_sink,
        )

        repository.update_session(result)

        await _safe_send(
            websocket,
            {
                "type": "session_completed",
                "session_id": session_id,
                "status": result.status,
                "end_reason": result.end_reason,
                "transfer_queue": result.transfer_queue,
                "variables": result.variables,
                "steps_executed": result.steps_executed,
                "ended_at": result.ended_at,
            },
        )

    except (
        SQLAlchemyError,
        FlowRuntimeError,
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
    ):
        runtime_session.status = "failed"
        runtime_session.end_reason = "runtime_exception"
        runtime_session.ended_at = datetime.now(UTC).isoformat()

        try:
            repository.update_session(runtime_session)
        except (SQLAlchemyError, KeyError):
            database.rollback()

        await _safe_send(
            websocket,
            {
                "type": "runtime_error",
                "session_id": session_id,
                "message": (
                    "The simulator encountered an internal error."
                ),
            },
        )

        await _safe_close(
            websocket,
            1011,
            "Runtime execution failed.",
        )
