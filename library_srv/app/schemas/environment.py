"""Book environment schemas for internal API."""
from typing import Optional

from pydantic import BaseModel


class BookEnvironmentInternal(BaseModel):
    """Book environment/setting for internal consumers."""

    time_period: Optional[str] = None
    world: Optional[str] = None
    country: Optional[str] = None
    settlement: Optional[str] = None
    environment_features: Optional[str] = None

    model_config = {"from_attributes": True}
