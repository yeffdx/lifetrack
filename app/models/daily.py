"""Datos que usan las pantallas de rutina y revisión."""
from datetime import date, datetime, time

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import Base


class Routine(Base):
    __tablename__ = "routines"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    timezone_name: Mapped[str] = mapped_column(String(80), nullable=False)
    review_time: Mapped[time] = mapped_column(Time, nullable=False)
    day_end: Mapped[time] = mapped_column(Time, nullable=False)
    available_start: Mapped[time | None] = mapped_column(Time)
    available_end: Mapped[time | None] = mapped_column(Time)
    availability_confirmed: Mapped[bool] = mapped_column(Boolean, server_default="0")
    weekdays: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    usual_activities: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    personal_goal: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    commute_minutes: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ScheduleBlock(Base):
    __tablename__ = "schedule_blocks"
    __table_args__ = (
        UniqueConstraint("user_id", "day", "kind", "start_time", "end_time"),
        CheckConstraint("kind IN ('available', 'busy', 'rest')"),
        CheckConstraint("start_time < end_time"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(10))
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)


class DailyReview(Base):
    __tablename__ = "daily_reviews"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "kind", "source_id", "source_created_at", "day", "revision"
        ),
        CheckConstraint("kind IN ('task', 'habit')"),
        CheckConstraint("status IN ('performed', 'skipped', 'rescheduled')"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    source_id: Mapped[int] = mapped_column(Integer, nullable=False)
    source_created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    original_date: Mapped[date | None] = mapped_column(Date)
    timezone_name: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(24))
    note: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    planned_minutes: Mapped[int | None] = mapped_column(Integer)
    actual_minutes: Mapped[int | None] = mapped_column(Integer)
    outside_schedule: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    proposed_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # El título y la fecha quedan aquí aunque luego se borre la actividad original.
