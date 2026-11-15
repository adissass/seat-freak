from sqlalchemy import Boolean, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base, CreatedAtMixin, bigint_pk


class User(CreatedAtMixin, Base):
    __tablename__ = "users"

    id: Mapped[bigint_pk]
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(100), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    home_city: Mapped[str | None] = mapped_column(String(100))
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


Index("uq_users_email_lower", func.lower(User.email), unique=True)
