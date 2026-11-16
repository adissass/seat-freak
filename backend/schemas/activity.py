from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from backend.schemas.catalog import EventSummary, MovieSummary, PriceOut
from backend.schemas.common import Currency, DbId, Money


class TargetIn(BaseModel):
    event_id: DbId | None = None
    movie_id: DbId | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.event_id is None) == (self.movie_id is None):
            raise ValueError("provide exactly one of event_id or movie_id")
        return self


class SavedItemOut(BaseModel):
    id: int
    item_type: Literal["event", "movie"]
    created_at: datetime
    event: EventSummary | None = None
    movie: MovieSummary | None = None


class AlertIn(TargetIn):
    target_price: Money = Field(gt=0, max_digits=10, decimal_places=2)
    currency: Currency = "USD"


class AlertOut(BaseModel):
    id: int
    event_id: int | None
    movie_id: int | None
    item_name: str
    target_price: Money
    currency: str
    is_active: bool
    triggered_at: datetime | None
    triggered_price: PriceOut | None
    created_at: datetime


class OrderIn(BaseModel):
    listing_id: DbId
    quantity: int = Field(ge=1, le=10)


class OrderOut(BaseModel):
    timezone: str | None = None
    time_tba: bool = False
    id: int
    listing_id: int
    item_type: Literal["event", "showtime"]
    item_name: str
    starts_at: datetime
    source: str
    quantity: int
    unit_price: Money
    total_price: Money
    currency: str
    status: str
    created_at: datetime
