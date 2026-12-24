from pydantic import BaseModel, ConfigDict, Field


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    flow_id: str = Field(
        min_length=1,
        max_length=128,
    )
    version: int = Field(ge=1)
