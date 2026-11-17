from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base, bigint_pk
from backend.models.events import Event
from backend.models.movies import Showtime

ONE_TARGET = "num_nonnulls(event_id, showtime_id) = 1"


class TicketListing(Base):
    __tablename__ = "ticket_listings"
    __table_args__ = (
        CheckConstraint(ONE_TARGET, name="exactly_one_target"),
        CheckConstraint("min_price >= 0", name="min_price_nonneg"),
        CheckConstraint("max_price IS NULL OR max_price >= min_price", name="max_gte_min"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_iso"),
        Index(
            "ix_ticket_listings_event_history",
            "event_id", "showtime_id", "source_code", text("fetched_at DESC"), text("id DESC"),
            postgresql_include=["min_price", "currency"],
        ),
        Index(
            "ix_ticket_listings_showtime_history",
            "showtime_id", "event_id", "source_code", text("fetched_at DESC"), text("id DESC"),
            postgresql_include=["min_price", "currency"],
        ),
        Index("ix_ticket_listings_min_price", "min_price"),
    )

    id: Mapped[bigint_pk]
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    showtime_id: Mapped[int | None] = mapped_column(ForeignKey("showtimes.id", ondelete="CASCADE"))
    source_code: Mapped[str] = mapped_column(ForeignKey("sources.code"), nullable=False)
    min_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    max_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="USD")
    url: Mapped[str | None] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    event: Mapped[Event | None] = relationship()
    showtime: Mapped[Showtime | None] = relationship()


view_metadata = MetaData()

current_listings = Table(
    "current_listings",
    view_metadata,
    Column("id", BigInteger, primary_key=True),
    Column("event_id", BigInteger),
    Column("showtime_id", BigInteger),
    Column("source_code", String),
    Column("min_price", Numeric(10, 2)),
    Column("max_price", Numeric(10, 2)),
    Column("currency", String),
    Column("url", Text),
    Column("fetched_at", DateTime(timezone=True)),
)

available_listings = Table(
    "available_listings",
    view_metadata,
    *(Column(c.name, c.type, primary_key=c.primary_key) for c in current_listings.columns),
)
"""Current listings whose seller is still selling (migration 0006): offers that can be shown as cheapest,
trigger alerts and be ordered. Event listings are excluded when their source's event_sources rows are all
offsale, soldout or cancelled; unknown or missing sale status and showtime listings stay available."""

CURRENT_LISTINGS_SQL = """
CREATE VIEW current_listings AS
SELECT DISTINCT ON (event_id, showtime_id, source_code)
       id, event_id, showtime_id, source_code, min_price, max_price, currency, url, fetched_at
FROM ticket_listings
ORDER BY event_id, showtime_id, source_code, fetched_at DESC, id DESC
"""
