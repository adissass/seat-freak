"""Wire models for the planned booking API, independent of legacy orders."""

from decimal import Decimal
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, RootModel

from backend.schemas.common import CleanStr, DbId

BookingMoney = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]
ReportMoney = Annotated[Decimal, Field(ge=0, decimal_places=2, allow_inf_nan=False)]
ResaleMoney = Annotated[BookingMoney, Field(gt=0)]
BookingCurrency = Literal["USD"]
BookingId = Annotated[DbId, Field(strict=True)]
EventType = Literal["movie", "concert", "sports"]
SectionType = Literal["assigned", "ga"]
BookingStatus = Literal["pending", "completed", "failed", "cancelled"]
HoldStatus = Literal["active", "completed", "expired", "cancelled"]
IdempotencyKey = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[\x21-\x7E]+$")]


def unique_ids(ids: list[int]) -> list[int]:
    if len(ids) != len(set(ids)):
        raise ValueError("IDs must be distinct")
    return ids


def known_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise ValueError("provide an IANA timezone") from exc
    return value


DistinctIds = Annotated[
    list[BookingId], Field(min_length=1, max_length=100, json_schema_extra={"uniqueItems": True}), AfterValidator(unique_ids),
]
Timezone = Annotated[CleanStr, Field(min_length=1, max_length=64), AfterValidator(known_timezone)]
Name = Annotated[CleanStr, Field(min_length=1, max_length=100)]


class BookingModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AssignedHoldIn(BookingModel):
    kind: Literal["assigned"]
    event_id: BookingId
    ticket_ids: DistinctIds


class GAHoldIn(BookingModel):
    kind: Literal["ga"]
    event_id: BookingId
    section_id: BookingId
    quantity: int = Field(strict=True, ge=1, le=100)


class ResaleHoldIn(BookingModel):
    kind: Literal["resale"]
    resale_id: BookingId


class HoldRequest(RootModel[Annotated[AssignedHoldIn | GAHoldIn | ResaleHoldIn, Field(discriminator="kind")]]):
    pass


class HoldIdsIn(BookingModel):
    hold_ids: DistinctIds


class ConfirmBookingIn(HoldIdsIn):
    payment_method: Literal["simulated"] = "simulated"


class SeatAvailability(BookingModel):
    ticket_id: BookingId
    seat_id: BookingId
    row_number: str
    seat_number: str
    price: BookingMoney
    availability: Literal["available", "held", "sold", "cancelled"]


class InventorySection(BookingModel):
    section_id: BookingId
    name: str
    section_type: SectionType
    capacity: int = Field(strict=True, gt=0, le=2**31 - 1)
    price: BookingMoney
    available_quantity: int = Field(ge=0)
    seats: list[SeatAvailability]


class InventoryOut(BookingModel):
    event_id: BookingId
    booking_state: Literal["bookable", "unconfigured", "unavailable"]
    reason: Literal["not_configured", "event_started", "event_not_sellable", "inventory_empty"] | None
    max_tickets_per_user: int | None
    resale_enabled: bool | None
    currency: BookingCurrency = "USD"
    server_time: AwareDatetime
    sections: list[InventorySection]


class HoldOut(BookingModel):
    id: BookingId
    ticket_id: BookingId
    event_id: BookingId
    section_id: BookingId
    resale_id: BookingId | None
    quoted_price: BookingMoney
    expires_at: AwareDatetime
    status: HoldStatus


class HoldsOut(BookingModel):
    holds: list[HoldOut]
    currency: BookingCurrency = "USD"
    server_time: AwareDatetime


class OwnedTicketOut(BookingModel):
    id: BookingId
    event_id: BookingId
    event_name: str
    starts_at: AwareDatetime
    timezone: str
    venue_name: str
    section_id: BookingId
    section_name: str
    seat_id: BookingId | None
    row_number: str | None
    seat_number: str | None
    status: Literal["sold", "cancelled"]
    resale_enabled: bool


class OrderItemOut(BookingModel):
    ticket_id: BookingId
    section_id: BookingId
    seat_id: BookingId | None
    resale_id: BookingId | None
    price: BookingMoney


class PaymentOut(BookingModel):
    id: BookingId
    amount: BookingMoney
    status: Literal["pending", "succeeded", "failed"]
    payment_method: Literal["simulated", "stripe_test"]


class BookingOrderOut(BookingModel):
    id: BookingId
    event_id: BookingId
    status: BookingStatus
    total_amount: BookingMoney
    currency: BookingCurrency = "USD"
    created_at: AwareDatetime
    items: list[OrderItemOut]
    payment: PaymentOut | None


class ResaleIn(BookingModel):
    ticket_id: BookingId
    price: ResaleMoney


class ResalePriceIn(BookingModel):
    price: ResaleMoney


class ResaleOut(BookingModel):
    id: BookingId
    ticket_id: BookingId
    event_id: BookingId
    section_id: BookingId
    seat_id: BookingId | None
    seller_id: BookingId
    price: ResaleMoney
    currency: BookingCurrency = "USD"
    status: Literal["active", "sold", "cancelled"]
    created_at: AwareDatetime


class VenueIn(BookingModel):
    name: Annotated[CleanStr, Field(min_length=1, max_length=200)]
    address: Annotated[CleanStr, Field(min_length=1, max_length=200)]
    city: Name
    capacity: int = Field(strict=True, gt=0, le=2**31 - 1)


class VenueOut(VenueIn):
    id: BookingId
    address: str | None
    capacity: int | None


class SectionIn(BookingModel):
    name: Name
    section_type: SectionType
    capacity: int = Field(strict=True, gt=0, le=2**31 - 1)


class SectionOut(SectionIn):
    id: BookingId
    venue_id: BookingId


class SeatIn(BookingModel):
    row_number: Annotated[CleanStr, Field(min_length=1, max_length=10)]
    seat_number: Annotated[CleanStr, Field(min_length=1, max_length=10)]


class SeatOut(SeatIn):
    id: BookingId
    section_id: BookingId


class EventPolicyIn(BookingModel):
    event_type: EventType
    max_tickets_per_user: int = Field(strict=True, gt=0, le=2**31 - 1)
    resale_enabled: bool


class BookingEventIn(EventPolicyIn):
    name: Annotated[CleanStr, Field(min_length=1, max_length=300)]
    venue_id: BookingId
    starts_at: AwareDatetime
    timezone: Timezone


class BookingEventOut(BookingModel):
    id: BookingId
    name: str
    venue_id: BookingId
    starts_at: AwareDatetime
    timezone: str | None
    event_type: EventType | None
    max_tickets_per_user: int | None
    resale_enabled: bool | None
    booking_enabled: bool


class EventSectionIn(BookingModel):
    section_id: BookingId
    price: BookingMoney


class ScreeningLinkIn(BookingModel):
    event_id: BookingId


class TheaterLinkIn(BookingModel):
    venue_id: BookingId


class ReportRow(BookingModel):
    event_id: BookingId
    completed_primary_orders: int = Field(ge=0)
    completed_resale_orders: int = Field(ge=0)
    primary_amount: ReportMoney
    resale_amount: ReportMoney
    failed_orders: int = Field(default=0, ge=0)
    cancelled_orders: int = Field(default=0, ge=0)
    pending_orders: int = Field(default=0, ge=0)
    currency: BookingCurrency = "USD"


class AdminScreeningOut(BookingModel):
    id: BookingId
    title: str
    theater_id: BookingId
    theater_name: str
    venue_id: BookingId | None
    event_id: BookingId | None
    starts_at: AwareDatetime


class BookingError(BookingModel):
    code: Literal[
        "selection_unavailable", "hold_expired", "offer_changed", "limit_exceeded",
        "event_unavailable", "not_configured", "idempotency_conflict", "invalid_transition",
    ]
    message: str


class BookingErrorOut(BookingModel):
    detail: BookingError
