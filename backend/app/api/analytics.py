from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.db_models import UserRecord
from app.services.analytics_service import FlowAnalyticsService

router = APIRouter(
    prefix="/api/flows",
    tags=["Flow Analytics"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/{flow_id}/analytics")
def get_flow_analytics(
    flow_id: str,
    database: Annotated[Session, Depends(get_db)],
    user: Annotated[UserRecord, Depends(get_current_user)],
) -> dict[str, Any]:
    analytics = FlowAnalyticsService(
        database
    ).get_flow_analytics(flow_id)

    if analytics is None:
        raise HTTPException(
            status_code=404,
            detail=f"Flow '{flow_id}' does not exist.",
        )

    return analytics
