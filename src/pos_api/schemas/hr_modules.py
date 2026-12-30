from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class HRModulePayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    values: dict[str, Any] = Field(default_factory=dict)
