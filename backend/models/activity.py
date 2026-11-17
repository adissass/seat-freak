from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base, CreatedAtMixin, bigint_pk
from backend.models.events import Event
from backend.models.movies import Movie
from backend.models.pricing import TicketListing

ONE_TARGET = "num_nonnulls(event_id, movie_id) = 1"
ORDER_STATUSES = ("pending", "confirmed", "cancelled")
SYNC_STATUSES = ("running", "ok", "skipped", "failed")


class SavedItem(CreatedAtMixin, Base):
    __tablename__ = "saved_items"
    __table_args__ = (
        CheckConstraint(ONE_TARGET, name="exactly_one_target"),
        UniqueConstraint("user_id", "event_id"),
        UniqueConstraint("user_id", "movie_id"),
        Index("ix_saved_items_event_id", "event_id"),
        Index("ix_saved_items_movie_id", "movie_id"),
    )

    id: Mapped[bigint_pk]
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    movie_id: Mapped[int | None] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"))

    event: Mapped[Event | None] = relationship()
    movie: Mapped[Movie | None] = relationship()


class PriceAlert(CreatedAtMixin, Base):
    __tablename__ = "price_alerts"
    __table_args__ = (
        CheckConstraint(ONE_TARGET, name="exactly_one_target"),
        CheckConstraint("target_price > 0", name="target_price_positive"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_iso"),
        CheckConstraint(
            "(triggered_at IS NULL) = (triggered_listing_id IS NULL)", name="trigger_fields_together"
        ),
        UniqueConstraint("user_id", "event_id"),
        UniqueConstraint("user_id", "movie_id"),
        Index("ix_price_alerts_pending", "event_id", "movie_id", postgresql_where=text("is_active AND triggered_at IS NULL")),
    )

    id: Mapped[bigint_pk]
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    movie_id: Mapped[int | None] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"))
    target_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="USD")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    triggered_listing_id: Mapped[int | None] = mapped_column(ForeignKey("ticket_listings.id", ondelete="SET NULL"))

    event: Mapped[Event | None] = relationship()
    movie: Mapped[Movie | None] = relationship()
    triggered_listing: Mapped[TicketListing | None] = relationship()


class Order(CreatedAtMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 10", name="quantity_range"),
        CheckConstraint("unit_price >= 0", name="unit_price_nonneg"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_iso"),
        CheckConstraint(f"status IN {ORDER_STATUSES}", name="status_valid"),
        UniqueConstraint("user_id", "idempotency_key"),
    )

    id: Mapped[bigint_pk]
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    listing_id: Mapped[int] = mapped_column(ForeignKey("ticket_listings.id", ondelete="RESTRICT"), index=True, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="confirmed")

    listing: Mapped[TicketListing] = relationship()


class SyncRun(Base):
    __tablename__ = "sync_runs"
    __table_args__ = (
        CheckConstraint(f"status IN {SYNC_STATUSES}", name="status_valid"),
        CheckConstraint("items_upserted >= 0", name="items_nonneg"),
        CheckConstraint("finished_at IS NULL OR finished_at >= started_at", name="finished_after_start"),
        Index("ix_sync_runs_lookup", "source_code", func.lower(text("area")), text("started_at DESC")),
    )

    id: Mapped[bigint_pk]
    source_code: Mapped[str] = mapped_column(ForeignKey("sources.code"), nullable=False)
    area: Mapped[str] = mapped_column(String(150), nullable=False)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    radius_miles: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="running")
    items_upserted: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    message: Mapped[str | None] = mapped_column(Text)
