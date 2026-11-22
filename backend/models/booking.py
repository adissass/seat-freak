"""Local ticket inventory; provider listings and legacy orders remain separate."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base, CreatedAtMixin, bigint_pk

SECTION_TYPES = ("assigned", "ga")
TICKET_STATUSES = ("available", "sold", "cancelled")
HOLD_STATUSES = ("active", "completed", "expired", "cancelled")
BOOKING_STATUSES = ("pending", "completed", "failed", "cancelled")
PAYMENT_STATUSES = ("pending", "succeeded", "failed")
PAYMENT_METHODS = ("simulated", "stripe_test")
RESALE_STATUSES = ("active", "sold", "cancelled")


class Section(Base):
    __tablename__ = "sections"
    __table_args__ = (
        UniqueConstraint("venue_id", "name"),
        UniqueConstraint("id", "venue_id"),
        CheckConstraint(f"section_type IN {SECTION_TYPES}", name="type_valid"),
        CheckConstraint("capacity > 0", name="capacity_positive"),
    )

    id: Mapped[bigint_pk]
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    section_type: Mapped[str] = mapped_column(String(20), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)


class Seat(Base):
    __tablename__ = "seats"
    __table_args__ = (
        UniqueConstraint("section_id", "row_number", "seat_number"),
        UniqueConstraint("id", "section_id"),
    )

    id: Mapped[bigint_pk]
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id", ondelete="RESTRICT"), nullable=False)
    row_number: Mapped[str] = mapped_column(String(10), nullable=False)
    seat_number: Mapped[str] = mapped_column(String(10), nullable=False)


class EventSection(Base):
    __tablename__ = "event_sections"
    __table_args__ = (
        ForeignKeyConstraint(["event_id", "venue_id"], ["events.id", "events.venue_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["section_id", "venue_id"], ["sections.id", "sections.venue_id"], ondelete="RESTRICT"),
        CheckConstraint("price >= 0 AND price <> 'NaN'::numeric", name="price_nonneg"),
        Index("ix_event_sections_section_id", "section_id"),
    )

    event_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    section_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # The composite references prove both sides use the same venue.
    venue_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        ForeignKeyConstraint(["event_id", "section_id"], ["event_sections.event_id", "event_sections.section_id"],
                             ondelete="RESTRICT"),
        ForeignKeyConstraint(["seat_id", "section_id"], ["seats.id", "seats.section_id"], ondelete="RESTRICT"),
        UniqueConstraint("event_id", "seat_id"),
        UniqueConstraint("id", "event_id"),
        CheckConstraint("price >= 0 AND price <> 'NaN'::numeric", name="price_nonneg"),
        CheckConstraint(f"status IN {TICKET_STATUSES}", name="status_valid"),
        CheckConstraint("(status <> 'sold' OR owner_id IS NOT NULL) AND "
                        "(status <> 'available' OR owner_id IS NULL)", name="ownership_state"),
        Index("ix_tickets_event_section_status", "event_id", "section_id", "status"),
        Index("ix_tickets_owner_id", "owner_id"),
    )

    id: Mapped[bigint_pk]
    event_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    section_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    seat_id: Mapped[int | None] = mapped_column(BigInteger)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="available")


class BookingOrder(CreatedAtMixin, Base):
    __tablename__ = "booking_orders"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key"),
        UniqueConstraint("id", "event_id"),
        CheckConstraint("total_amount >= 0 AND total_amount <> 'NaN'::numeric", name="total_nonneg"),
        CheckConstraint("currency = 'USD'", name="currency_usd"),
        CheckConstraint(f"status IN {BOOKING_STATUSES}", name="status_valid"),
        CheckConstraint("idempotency_key ~ '^[!-~]{1,128}$'", name="idempotency_key_valid"),
        CheckConstraint("request_fingerprint ~ '^[0-9a-f]{64}$'", name="request_fingerprint_valid"),
    )

    id: Mapped[bigint_pk]
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="RESTRICT"), nullable=False, index=True)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="USD")
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pending")
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        ForeignKeyConstraint(["order_id", "event_id"], ["booking_orders.id", "booking_orders.event_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["ticket_id", "event_id"], ["tickets.id", "tickets.event_id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["resale_id", "ticket_id"], ["resales.id", "resales.ticket_id"], ondelete="RESTRICT"),
        UniqueConstraint("order_id", "ticket_id"),
        CheckConstraint("price >= 0 AND price <> 'NaN'::numeric", name="price_nonneg"),
        Index("ix_order_items_ticket_id", "ticket_id"),
    )

    id: Mapped[bigint_pk]
    order_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ticket_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    event_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    resale_id: Mapped[int | None] = mapped_column(BigInteger)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount >= 0 AND amount <> 'NaN'::numeric", name="amount_nonneg"),
        CheckConstraint(f"status IN {PAYMENT_STATUSES}", name="status_valid"),
        CheckConstraint(f"payment_method IN {PAYMENT_METHODS}", name="method_valid"),
    )

    id: Mapped[bigint_pk]
    order_id: Mapped[int] = mapped_column(ForeignKey("booking_orders.id", ondelete="RESTRICT"), unique=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pending")
    payment_method: Mapped[str] = mapped_column(String(30), nullable=False, server_default="simulated")


class Resale(CreatedAtMixin, Base):
    __tablename__ = "resales"
    __table_args__ = (
        UniqueConstraint("id", "ticket_id"),
        CheckConstraint("price > 0 AND price <> 'NaN'::numeric", name="price_positive"),
        CheckConstraint(f"status IN {RESALE_STATUSES}", name="status_valid"),
        Index("uq_resales_active_ticket", "ticket_id", unique=True, postgresql_where=text("status = 'active'")),
        Index("ix_resales_seller_id", "seller_id"),
    )

    id: Mapped[bigint_pk]
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="RESTRICT"), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")


class ReserveSeat(CreatedAtMixin, Base):
    __tablename__ = "reserve_seat"
    __table_args__ = (
        ForeignKeyConstraint(["resale_id", "ticket_id"], ["resales.id", "resales.ticket_id"], ondelete="RESTRICT"),
        CheckConstraint("quoted_price >= 0 AND quoted_price <> 'NaN'::numeric", name="quote_nonneg"),
        CheckConstraint("expires_at > created_at", name="expiry_after_creation"),
        CheckConstraint(f"status IN {HOLD_STATUSES}", name="status_valid"),
        Index("uq_reserve_seat_active_ticket", "ticket_id", unique=True, postgresql_where=text("status = 'active'")),
        Index("ix_reserve_seat_user_status_expiry", "user_id", "status", "expires_at"),
    )

    id: Mapped[bigint_pk]
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="RESTRICT"), nullable=False)
    resale_id: Mapped[int | None] = mapped_column(BigInteger)
    quoted_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")
