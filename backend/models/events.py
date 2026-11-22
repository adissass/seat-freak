from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base, CreatedAtMixin, FitsStrings, bigint_pk
from backend.models.reference import Category

EVENT_STATUSES = ("scheduled", "cancelled", "postponed", "rescheduled")
BOOKING_EVENT_TYPES = ("movie", "concert", "sports")
STATUS_SEVERITY = ("scheduled", "rescheduled", "postponed", "cancelled")
DEFAULT_TIMEZONE = "America/New_York"
LONGEST_LOCAL_DAY = timedelta(hours=25)
TZ = f"coalesce(timezone, '{DEFAULT_TIMEZONE}')"
AVAILABLE_UNTIL_SQL = (
    f"CASE WHEN time_tba THEN timezone({TZ}, date_trunc('day', timezone({TZ}, starts_at)) + interval '1 day') "
    "ELSE starts_at END"
)
SALE_STATUSES = ("onsale", "offsale", "soldout", "cancelled", "unknown")
UNAVAILABLE_SALE_STATUSES = ("offsale", "soldout", "cancelled")

LAT_CHECK = "latitude IS NULL OR latitude BETWEEN -90 AND 90"
LON_CHECK = "longitude IS NULL OR longitude BETWEEN -180 AND 180"


def valid_timezone(name: str | None) -> str | None:
    try:
        return name if name and ZoneInfo(name) else None
    except (ZoneInfoNotFoundError, ValueError):
        return None


def tba_day_end(starts_at: datetime, timezone: str | None) -> datetime:
    """End of a time-TBA event's local calendar day: the next local midnight, 23, 24 or 25 hours later."""
    tz = ZoneInfo(valid_timezone(timezone) or DEFAULT_TIMEZONE)
    day = starts_at.astimezone(tz).date() + timedelta(days=1)
    return datetime.combine(day, time.min, tzinfo=tz).astimezone(UTC)


class Venue(FitsStrings, CreatedAtMixin, Base):
    __tablename__ = "venues"
    __table_args__ = (
        CheckConstraint(LAT_CHECK, name="latitude_range"),
        CheckConstraint(LON_CHECK, name="longitude_range"),
        CheckConstraint("capacity IS NULL OR capacity > 0", name="capacity_positive"),
        Index("ix_venues_city_state", func.lower(text("city")), "state"),
        Index("ix_venues_postal_code", "postal_code"),
    )

    id: Mapped[bigint_pk]
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str | None] = mapped_column(String(50))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(2), nullable=False, server_default="US")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    capacity: Mapped[int | None] = mapped_column(Integer)

    sources: Mapped[list["VenueSource"]] = relationship(back_populates="venue")


class VenueSource(FitsStrings, Base):
    __tablename__ = "venue_sources"
    __table_args__ = (UniqueConstraint("source_code", "external_id"),)

    id: Mapped[bigint_pk]
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id", ondelete="CASCADE"), index=True, nullable=False)
    source_code: Mapped[str] = mapped_column(ForeignKey("sources.code"), nullable=False)
    external_id: Mapped[str] = mapped_column(String(100), nullable=False)
    url: Mapped[str | None] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    venue: Mapped[Venue] = relationship(back_populates="sources")


class Event(FitsStrings, CreatedAtMixin, Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("id", "venue_id"),
        CheckConstraint(f"event_type IN {BOOKING_EVENT_TYPES}", name="booking_type_valid"),
        CheckConstraint("max_tickets_per_user > 0", name="booking_limit_positive"),
        CheckConstraint("NOT booking_enabled OR (event_type IS NOT NULL AND max_tickets_per_user IS NOT NULL "
                        "AND resale_enabled IS NOT NULL AND NOT time_tba)", name="booking_configured"),
        CheckConstraint(f"status IN {EVENT_STATUSES}", name="status_valid"),
        CheckConstraint("ends_at IS NULL OR ends_at >= starts_at", name="ends_after_start"),
        Index("ix_events_venue_starts_at", "venue_id", "starts_at"),
    )

    id: Mapped[bigint_pk]
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), index=True)
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id"), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    timezone: Mapped[str | None] = mapped_column(String(64))
    time_tba: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    available_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), Computed(AVAILABLE_UNTIL_SQL, persisted=True))
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="scheduled")
    image_url: Mapped[str | None] = mapped_column(Text)
    event_type: Mapped[str | None] = mapped_column(String(20))
    max_tickets_per_user: Mapped[int | None] = mapped_column(Integer)
    resale_enabled: Mapped[bool | None] = mapped_column(Boolean)
    booking_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    venue: Mapped[Venue] = relationship()
    category: Mapped[Category | None] = relationship()
    sources: Mapped[list["EventSource"]] = relationship(back_populates="event", order_by="EventSource.source_code")
    performer_links: Mapped[list["EventPerformer"]] = relationship(
        back_populates="event", order_by="EventPerformer.billing_order", cascade="all, delete-orphan"
    )

    def has_started(self, now: datetime) -> bool:
        """A time-TBA event (stored at local midnight) stays available until its local day is over.
        Same boundary as the generated available_until column used in SQL."""
        return (tba_day_end(self.starts_at, self.timezone) if self.time_tba else self.starts_at) <= now


class EventSource(FitsStrings, Base):
    __tablename__ = "event_sources"
    __table_args__ = (
        UniqueConstraint("source_code", "external_id"),
        CheckConstraint(f"sale_status IN {SALE_STATUSES}", name="sale_status_valid"),
        CheckConstraint(f"status IN {EVENT_STATUSES}", name="status_valid"),
    )

    id: Mapped[bigint_pk]
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True, nullable=False)
    source_code: Mapped[str] = mapped_column(ForeignKey("sources.code"), nullable=False)
    external_id: Mapped[str] = mapped_column(String(100), nullable=False)
    url: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="scheduled")
    sale_status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="unknown")
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )

    event: Mapped[Event] = relationship(back_populates="sources")


class Performer(FitsStrings, CreatedAtMixin, Base):
    __tablename__ = "performers"
    __table_args__ = (Index("ix_performers_name_lower", func.lower(text("name"))),)

    id: Mapped[bigint_pk]
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    performer_type: Mapped[str | None] = mapped_column(String(50))
    image_url: Mapped[str | None] = mapped_column(Text)


class PerformerSource(FitsStrings, Base):
    __tablename__ = "performer_sources"
    __table_args__ = (UniqueConstraint("source_code", "external_id"),)

    id: Mapped[bigint_pk]
    performer_id: Mapped[int] = mapped_column(
        ForeignKey("performers.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_code: Mapped[str] = mapped_column(ForeignKey("sources.code"), nullable=False)
    external_id: Mapped[str] = mapped_column(String(100), nullable=False)
    url: Mapped[str | None] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class EventPerformer(Base):
    __tablename__ = "event_performers"
    __table_args__ = (CheckConstraint("billing_order >= 1", name="billing_order_positive"),)

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    performer_id: Mapped[int] = mapped_column(
        ForeignKey("performers.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    billing_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="1")
    is_headliner: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))

    event: Mapped[Event] = relationship(back_populates="performer_links")
    performer: Mapped[Performer] = relationship()

