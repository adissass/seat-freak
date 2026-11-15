from collections.abc import Iterator
from datetime import datetime
from typing import Annotated

from sqlalchemy import BigInteger, DateTime, Identity, Integer, MetaData, String, create_engine, event, func
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from backend.config import get_settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

bigint_pk = Annotated[int, mapped_column(BigInteger, Identity(always=True), primary_key=True)]
int_pk = Annotated[int, mapped_column(Integer, Identity(always=True), primary_key=True)]


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class FitsStrings:
    """Rows filled from external APIs: over-long strings are trimmed to the column length on flush."""


@event.listens_for(Session, "before_flush")
def _trim_external_strings(session: Session, flush_context, instances) -> None:
    for obj in (*session.new, *session.dirty):
        if not isinstance(obj, FitsStrings):
            continue
        for column in obj.__table__.columns:
            length = getattr(column.type, "length", None) if isinstance(column.type, String) else None
            value = getattr(obj, column.key, None)
            if length and isinstance(value, str) and len(value) > length:
                setattr(obj, column.key, value[:length])


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


def contains(text: str) -> str:
    """ILIKE pattern matching `text` literally anywhere; use with escape="\\"."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
