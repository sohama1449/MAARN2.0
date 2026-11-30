from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Str80 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Str120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Str200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
PositiveQty = Annotated[float, Field(gt=0, le=1e9)]
NonNegMoney = Annotated[float, Field(ge=0, le=1e11)]

LANGUAGES = {"en", "mr", "hi"}
AREA_UNITS = {"acre", "hectare", "guntha"}
MASS_UNITS = {"kg", "quintal", "tonne"}


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TimestampedOut(ORM):
    id: int
    created_at: datetime
    updated_at: datetime


class Message(BaseModel):
    message: str
