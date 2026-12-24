from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.flow_validator import validate_flow
from app.models.db_models import FlowRecord, FlowVersionRecord
from app.schemas.flow import FlowDefinition
from app.schemas.flow_api import FlowContent


class FlowNotFoundError(Exception):
    pass


class FlowAlreadyExistsError(Exception):
    pass


class FlowVersionNotFoundError(Exception):
    pass


class InvalidFlowError(Exception):
    def __init__(self, issues: list) -> None:
        self.issues = issues
        super().__init__("The flow failed validation.")


class FlowRepository:
    def __init__(self, database: Session) -> None:
        self.database = database

    @staticmethod
    def _validate(flow: FlowDefinition) -> None:
        issues = validate_flow(flow)

        if issues:
            raise InvalidFlowError(issues)

    def create_flow(
        self,
        flow_id: str,
        name: str,
        description: str | None,
        content: FlowContent,
    ) -> FlowVersionRecord:
        if self.database.get(FlowRecord, flow_id) is not None:
            raise FlowAlreadyExistsError(
                f"Flow '{flow_id}' already exists."
            )

        flow = FlowDefinition(
            flow_id=flow_id,
            version=1,
            start=content.start,
            nodes=content.nodes,
        )

        self._validate(flow)

        record = FlowRecord(
            id=flow_id,
            name=name,
            description=description,
        )

        version = FlowVersionRecord(
            flow_id=flow_id,
            version_number=1,
            flow_json=flow.model_dump(mode="json"),
            is_published=False,
        )

        try:
            self.database.add(record)
            self.database.add(version)
            self.database.commit()
            self.database.refresh(version)
            return version
        except SQLAlchemyError:
            self.database.rollback()
            raise

    def save_version(
        self,
        flow_id: str,
        content: FlowContent,
    ) -> FlowVersionRecord:
        flow_record = self.database.get(FlowRecord, flow_id)

        if flow_record is None:
            raise FlowNotFoundError(
                f"Flow '{flow_id}' does not exist."
            )

        latest_version = self.database.scalar(
            select(func.max(FlowVersionRecord.version_number))
            .where(FlowVersionRecord.flow_id == flow_id)
        )

        next_version = (latest_version or 0) + 1

        flow = FlowDefinition(
            flow_id=flow_id,
            version=next_version,
            start=content.start,
            nodes=content.nodes,
        )

        self._validate(flow)

        record = FlowVersionRecord(
            flow_id=flow_id,
            version_number=next_version,
            flow_json=flow.model_dump(mode="json"),
            is_published=False,
        )

        flow_record.updated_at = datetime.now(UTC).isoformat()

        try:
            self.database.add(record)
            self.database.commit()
            self.database.refresh(record)
            return record
        except SQLAlchemyError:
            self.database.rollback()
            raise

    def get_flow(
        self,
        flow_id: str,
    ) -> FlowRecord | None:
        return self.database.get(FlowRecord, flow_id)

    def list_flows(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[FlowRecord], int]:
        total = self.database.scalar(
            select(func.count()).select_from(FlowRecord)
        ) or 0

        statement = (
            select(FlowRecord)
            .order_by(FlowRecord.created_at.desc())
            .limit(max(1, min(limit, 100)))
            .offset(max(0, offset))
        )

        items = list(
            self.database.scalars(statement).all()
        )

        return items, total

    def list_versions(
        self,
        flow_id: str,
    ) -> list[FlowVersionRecord]:
        if self.get_flow(flow_id) is None:
            raise FlowNotFoundError(
                f"Flow '{flow_id}' does not exist."
            )

        statement = (
            select(FlowVersionRecord)
            .where(FlowVersionRecord.flow_id == flow_id)
            .order_by(FlowVersionRecord.version_number.desc())
        )

        return list(
            self.database.scalars(statement).all()
        )

    def get_version(
        self,
        flow_id: str,
        version_number: int,
    ) -> FlowVersionRecord | None:
        return self.database.scalar(
            select(FlowVersionRecord).where(
                FlowVersionRecord.flow_id == flow_id,
                FlowVersionRecord.version_number == version_number,
            )
        )

    def publish_version(
        self,
        flow_id: str,
        version_number: int,
    ) -> FlowVersionRecord:
        version = self.get_version(flow_id, version_number)

        if version is None:
            raise FlowVersionNotFoundError(
                f"Flow '{flow_id}' version {version_number} "
                "does not exist."
            )

        try:
            # Only one published version per flow.
            self.database.execute(
                update(FlowVersionRecord)
                .where(FlowVersionRecord.flow_id == flow_id)
                .values(is_published=False)
            )

            version.is_published = True
            self.database.commit()
            self.database.refresh(version)

            return version

        except SQLAlchemyError:
            self.database.rollback()
            raise

    @staticmethod
    def serialize_version(
        version: FlowVersionRecord,
        include_flow: bool = True,
    ) -> dict[str, Any]:
        result = {
            "id": version.id,
            "flow_id": version.flow_id,
            "version": version.version_number,
            "is_published": version.is_published,
            "created_at": version.created_at,
        }

        if include_flow:
            result["flow"] = version.flow_json

        return result
