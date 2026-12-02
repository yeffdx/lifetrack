"""Accounts contain no unnecessary personal information."""
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    session_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    focus_preference: Mapped["FocusPreference | None"] = relationship(
        cascade="all, delete-orphan", passive_deletes=True,
    )


class FocusPreference(Base):
    __tablename__ = "focus_preferences"
    __table_args__ = (
        CheckConstraint("focus IN ('task', 'habit')"),
        CheckConstraint("rest_minutes IN (5, 10, 15)"),
        CheckConstraint("focus IS NOT NULL OR rest_minutes IS NOT NULL"),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
    )
    focus: Mapped[str | None] = mapped_column(String(8))
    rest_minutes: Mapped[int | None] = mapped_column(Integer)


class LoginAttempt(Base):
    """Short-lived counters; keys are hashed and never contain passwords."""
    __tablename__ = "login_attempts"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    window_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class DemoClock(Base):
    """La fábrica de demostración vincula el reloj con la cuenta sembrada."""
    __tablename__ = "demo_clocks"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
    )
    instant_utc: Mapped[datetime | None] = mapped_column(DateTime)
