"""SQLAlchemy ORM models for the history that names public."""

from __future__ import annotations

from sqlalchemy import Enum, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class JobDB(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(Enum("new", "done", "failed", name="job_status"), nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
