from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class ResolvedSetting(BaseModel):
    model_config = ConfigDict(frozen=True)

    value: Any
    origin: Literal["user", "default", "method"]
    source: str
    provisional: bool
