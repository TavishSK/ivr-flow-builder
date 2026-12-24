from pydantic import BaseModel, ConfigDict, Field

from app.schemas.flow import FlowNode


class FlowContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: str = Field(min_length=1)
    nodes: dict[str, FlowNode] = Field(min_length=1)


class FlowCreateRequest(FlowContent):
    flow_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)


class FlowListResponse(BaseModel):
    items: list[dict]
    total: int
    limit: int
    offset: int
