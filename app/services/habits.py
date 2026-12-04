from datetime import date, timedelta

from sqlalchemy import select

from app.analytics.functional import habit_stats
from app.clock import local_today
from app.extensions import db
from app.models import Habit, HabitCheckin
from app.security import assert_owner, current_user_id
from .validation import ValidationError, estimated_minutes, optional_date, required_text


class HabitService:
    @staticmethod
    def _weekdays(data: dict) -> str:
        frequency = data.get("frequency", "daily")
        if frequency not in {"daily", "weekdays"}:
            raise ValidationError("La frecuencia no es válida.")
        selected = (
            data.getlist("weekdays") if hasattr(data, "getlist")
            else data.get("weekdays", [])
        )
        values = sorted({str(value) for value in selected})
        valid_days = {str(i) for i in range(7)}
        if frequency == "weekdays" and (not values or not set(values) <= valid_days):
            raise ValidationError("Selecciona al menos un día de la semana.")
        return ",".join(values) if frequency == "weekdays" else ""

    @staticmethod
    def _start_date(value: str | None, default: date) -> date:
        start = optional_date(value, "La fecha inicial") or default
        if start < local_today() - timedelta(days=3650):
            raise ValidationError("La fecha inicial no puede ser de hace más de 10 años.")
        return start

    @staticmethod
    def create(data: dict) -> Habit:
        start_date = HabitService._start_date(data.get("start_date"), local_today())
        habit = Habit(
            user_id=current_user_id(),
            name=required_text(data.get("name"), "El nombre", 120),
            frequency=data.get("frequency", "daily"),
            estimated_minutes=estimated_minutes(data.get("estimated_minutes")),
            weekdays=HabitService._weekdays(data),
            start_date=start_date,
        )
        db.session.add(habit)
        db.session.commit()
        return habit

    @staticmethod
    def update(habit: Habit, data: dict) -> Habit:
        assert_owner(habit)
        habit.name = required_text(data.get("name"), "El nombre", 120)
        habit.frequency = data.get("frequency", "daily")
        habit.weekdays = HabitService._weekdays(data)
        if "estimated_minutes" in data:
            habit.estimated_minutes = estimated_minutes(data["estimated_minutes"])
        habit.start_date = HabitService._start_date(data.get("start_date"), habit.start_date)
        habit.active = data.get("active") == "on"
        db.session.commit()
        return habit

    @staticmethod
    def check_in(habit: Habit, checkin_day: date | None = None) -> HabitCheckin:
        assert_owner(habit)
        checkin_day = checkin_day or local_today()
        existing = db.session.scalar(select(HabitCheckin).where(
            HabitCheckin.habit_id == habit.id, HabitCheckin.checkin_date == checkin_day,
        ))
        return HabitService.set_checkin(
            habit, checkin_day, not existing.completed if existing else True
        )

    @staticmethod
    def set_checkin(habit, checkin_day, completed, commit=True, today=None):
        assert_owner(habit)
        if checkin_day > (today or local_today()) or not habit.scheduled_on(checkin_day):
            raise ValidationError("Solo puedes registrar días programados que ya ocurrieron.")
        checkin = db.session.scalar(select(HabitCheckin).where(
            HabitCheckin.habit_id == habit.id,
            HabitCheckin.checkin_date == checkin_day,
        ))
        if checkin:
            checkin.completed = completed
        else:
            checkin = HabitCheckin(habit=habit, checkin_date=checkin_day, completed=completed)
            db.session.add(checkin)
        if commit:
            db.session.commit()
        return checkin

    @staticmethod
    def stats(habit: Habit, end: date | None = None) -> dict:
        return habit_stats(habit, end)

    @staticmethod
    def delete(habit: Habit) -> None:
        assert_owner(habit)
        db.session.delete(habit)
        db.session.commit()
