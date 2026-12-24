from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.db_models import UserRecord
from app.schemas.flow_api import FlowContent, FlowCreateRequest
from app.services.flow_repository import (
    FlowAlreadyExistsError,
    FlowNotFoundError,
    FlowRepository,
    FlowVersionNotFoundError,
    InvalidFlowError,
)

router = APIRouter(
    prefix="/api/flows",
    tags=["Flow Management"],
    dependencies=[Depends(get_current_user)],
)


def validation_response(error: InvalidFlowError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "flow_validation_failed",
            "message": "The flow failed server-side validation.",
            "issues": [
                {
                    "code": issue.code,
                    "node_id": issue.node_id,
                    "message": issue.message,
                }
                for issue in error.issues
            ],
        },
    )


def serialize_summary(record: Any) -> dict:
    return {
        "flow_id": record.id,
        "name": record.name,
        "description": record.description,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


def _repository(database: Session) -> FlowRepository:
    return FlowRepository(database)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
)
def create_flow(
    body: FlowCreateRequest,
    database: Annotated[Session, Depends(get_db)],
    user: Annotated[UserRecord, Depends(get_current_user)],
) -> dict:
    repository = _repository(database)

    try:
        version = repository.create_flow(
            flow_id=body.flow_id,
            name=body.name,
            description=body.description,
            content=FlowContent(
                start=body.start,
                nodes=body.nodes,
            ),
        )

    except FlowAlreadyExistsError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error

    except InvalidFlowError as error:
        raise validation_response(error) from error

    return {
        "message": "Flow created successfully.",
        "flow_id": body.flow_id,
        "name": body.name,
        "version": repository.serialize_version(version),
    }


@router.get("")
def list_flows(
    database: Annotated[Session, Depends(get_db)],
    user: Annotated[UserRecord, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    records, total = _repository(database).list_flows(
        limit=limit,
        offset=offset,
    )

    return {
        "items": [
            serialize_summary(record)
            for record in records
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{flow_id}")
def get_flow(
    flow_id: str,
    database: Annotated[Session, Depends(get_db)],
    user: Annotated[UserRecord, Depends(get_current_user)],
) -> dict:
    repository = _repository(database)
    record = repository.get_flow(flow_id)

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flow '{flow_id}' does not exist.",
        )

    versions = repository.list_versions(flow_id)

    latest = versions[0] if versions else None

    published = next(
        (version for version in versions if version.is_published),
        None,
    )

    return {
        **serialize_summary(record),
        "latest_version": (
            repository.serialize_version(latest)
            if latest else None
        ),
        "published_version": (
            published.version_number
            if published else None
        ),
    }


@router.post(
    "/{flow_id}/versions",
    status_code=status.HTTP_201_CREATED,
)
def create_flow_version(
    flow_id: str,
    body: FlowContent,
    database: Annotated[Session, Depends(get_db)],
    user: Annotated[UserRecord, Depends(get_current_user)],
) -> dict:
    repository = _repository(database)

    try:
        version = repository.save_version(flow_id, body)

    except FlowNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    except InvalidFlowError as error:
        raise validation_response(error) from error

    return {
        "message": "Flow version saved successfully.",
        **repository.serialize_version(version),
    }


@router.get("/{flow_id}/versions")
def list_flow_versions(
    flow_id: str,
    database: Annotated[Session, Depends(get_db)],
    user: Annotated[UserRecord, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    repository = _repository(database)

    try:
        versions = repository.list_versions(flow_id)

    except FlowNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    total = len(versions)
    selected = versions[offset:offset + limit]

    return {
        "items": [
            repository.serialize_version(version)
            for version in selected
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{flow_id}/versions/{version_number}")
def get_flow_version(
    flow_id: str,
    version_number: int,
    database: Annotated[Session, Depends(get_db)],
    user: Annotated[UserRecord, Depends(get_current_user)],
) -> dict:
    version = _repository(database).get_version(
        flow_id,
        version_number,
    )

    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Flow version does not exist.",
        )

    return _repository(database).serialize_version(version)


@router.post(
    "/{flow_id}/versions/{version_number}/publish",
)
def publish_flow_version(
    flow_id: str,
    version_number: int,
    database: Annotated[Session, Depends(get_db)],
    user: Annotated[UserRecord, Depends(get_current_user)],
) -> dict:
    repository = _repository(database)

    try:
        version = repository.publish_version(
            flow_id,
            version_number,
        )

    except FlowVersionNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    return {
        "message": "Flow version published successfully.",
        **repository.serialize_version(version),
    }
