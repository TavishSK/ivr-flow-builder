from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FlowModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class PromptNode(FlowModel):
    type: Literal["prompt"]
    text: str = Field(min_length=1)
    next: str = Field(min_length=1)


class CollectNode(FlowModel):
    type: Literal["collect"]
    timeout_seconds: float = Field(gt=0)
    max_retries: int = Field(ge=0)
    next: str = Field(min_length=1)
    no_input: str = Field(min_length=1)
    save_as: str = Field(default="last_input", min_length=1)


class AIIntentNode(FlowModel):
    type: Literal["ai_intent"]
    intents: list[str] = Field(min_length=1)
    confidence_threshold: float = Field(ge=0, le=1)
    edges: dict[str, str]

    @field_validator("intents")
    @classmethod
    def validate_intents(cls, values: list[str]) -> list[str]:
        if any(not intent.strip() for intent in values):
            raise ValueError("Intents cannot contain empty values.")

        if len(values) != len(set(values)):
            raise ValueError("Intent names must be unique.")

        if "fallback" in values:
            raise ValueError("'fallback' is reserved for the fallback edge.")

        return values


class BranchCondition(FlowModel):
    field: str = Field(min_length=1)
    operator: Literal[
        "eq",
        "neq",
        "contains",
        "gt",
        "gte",
        "lt",
        "lte",
    ]
    value: Any
    target: str = Field(min_length=1)


class BranchNode(FlowModel):
    type: Literal["branch"]
    conditions: list[BranchCondition]
    default: str = Field(min_length=1)


class TransferNode(FlowModel):
    type: Literal["transfer"]
    queue_name: str = Field(min_length=1)


class EndNode(FlowModel):
    type: Literal["end"]
    reason: str = Field(min_length=1)


FlowNode = Annotated[
    PromptNode
    | CollectNode
    | AIIntentNode
    | BranchNode
    | TransferNode
    | EndNode,
    Field(discriminator="type"),
]


class FlowDefinition(FlowModel):
    flow_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    start: str = Field(min_length=1)
    nodes: dict[str, FlowNode] = Field(min_length=1)

    @field_validator("nodes")
    @classmethod
    def validate_node_ids(
        cls,
        nodes: dict[str, FlowNode],
    ) -> dict[str, FlowNode]:
        if any(not node_id.strip() for node_id in nodes):
            raise ValueError("Node IDs cannot be empty.")

        return nodes
