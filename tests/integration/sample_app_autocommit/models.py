"""SQLAlchemy ORM models for the migrations that leave the transaction (issue #72)."""

from __future__ import annotations

from sqlalchemy import BigInteger, Index, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class EventDB(Base):
    """Partitioned by ``id``; the partition ``events_p1`` lives only in the migrations."""

    __tablename__ = "events"
    __table_args__ = (Index("ix_events_user_id", "user_id"), {"postgresql_partition_by": "RANGE (id)"})

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)


class UserDB(Base):
    __tablename__ = "users"
    __table_args__ = (Index("ix_users_email", "email"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
