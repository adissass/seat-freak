from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from backend.schemas.common import ORM, CleanStr


class SyncIn(BaseModel):
    city: Annotated[CleanStr | None, Field(min_length=1, max_length=100)] = None
    state: Annotated[CleanStr | None, Field(min_length=1, max_length=50)] = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_miles: int | None = Field(default=None, ge=1, le=300)
    force: bool = False
    events: bool = True
    movies: bool = True


class SyncAccepted(BaseModel):
    status: str
    area: str


class SyncRunOut(ORM):
    id: int
    source_code: str
    area: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    items_upserted: int
    message: str | None
