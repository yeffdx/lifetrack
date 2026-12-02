"""Agenda, revisión y oportunidades del día de la cuenta."""
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from app.analytics.availability import Candidate, detect_slots, history_signals, recommend
from app.extensions import db
from app.models import DailyReview, Habit, HabitCheckin, Task
from app.security import current_user_id, owned_or_404, owned_query
from .habits import HabitService
from .routine import RoutineService, optional_minutes, short_note
from .tasks import TaskService
from .validation import ValidationError, optional_date

STATUSES = {"performed": "Realizada", "skipped": "No realizada", "rescheduled": "Reprogramar"}
REASONS = {
    "commute": "Traslado", "duration": "Tomó más tiempo", "commitment": "Otro compromiso",
    "rest_health": "Descanso o salud", "other": "Otro motivo",
}


@dataclass(frozen=True)
class DailyItem:
    kind: str
    source_id: int
    title: str
    source_done: bool
    original_date: date | None
    review: DailyReview | None
    source_created_at: datetime
    estimated_minutes: int | None
    priority: str | None = None


def _task_item(task, review=None):
    return DailyItem(
        "task", task.id, task.title, task.status == "completed", task.due_date,
        review, task.created_at, task.estimated_minutes, task.priority,
    )


class DailyService:
    @staticmethod
    def records(start, end):
        return list(db.session.scalars(select(DailyReview).where(
            DailyReview.user_id == current_user_id(),
            DailyReview.day.between(start, end),
        ).order_by(DailyReview.id)))

    @staticmethod
    def latest(records):
        # Cada corrección agrega una fila; D3 usa la última versión, no la suma.
        return {
            (row.day, row.kind, row.source_id, row.source_created_at): row
            for row in records
        }

    @staticmethod
    def items(day, today=None):
        today = today or RoutineService.local_now().date()
        latest = DailyService.latest(DailyService.records(day, day))
        conditions = [Task.due_date == day]
        if any(key[1] == "task" for key in latest):
            reviewed = select(DailyReview.id).where(
                DailyReview.user_id == Task.user_id, DailyReview.day == day,
                DailyReview.kind == "task", DailyReview.source_id == Task.id,
                DailyReview.source_created_at == Task.created_at,
            )
            conditions.append(reviewed.exists())
        if day == today:
            conditions.append((Task.due_date < day) & (Task.status == "pending"))
        tasks = db.session.scalars(owned_query(Task).where(or_(*conditions)).order_by(
            Task.due_date, Task.id
        ))
        items = [_task_item(
            task, latest.get((day, "task", task.id, task.created_at)),
        ) for task in tasks]
        checked_today = select(HabitCheckin.id).where(
            HabitCheckin.habit_id == Habit.id, HabitCheckin.checkin_date == day,
            HabitCheckin.completed.is_(True),
        ).exists()
        habits = db.session.execute(owned_query(Habit).add_columns(checked_today))
        for habit, done in habits:
            review = latest.get((day, "habit", habit.id, habit.created_at))
            if (habit.active and habit.scheduled_on(day)) or review:
                items.append(DailyItem(
                    "habit", habit.id, habit.name,
                    done, day, review, habit.created_at, habit.estimated_minutes,
                ))
        return items

    @staticmethod
    def _recent_observations(day):
        # Proyectamos solo los indicadores; notas e historial de correcciones quedan en SQLite.
        latest_ids = select(func.max(DailyReview.id)).where(
            DailyReview.user_id == current_user_id(),
            DailyReview.day.between(day - timedelta(days=27), day),
        ).group_by(
            DailyReview.day, DailyReview.kind, DailyReview.source_id, DailyReview.source_created_at
        )
        return db.session.execute(select(
            DailyReview.kind, DailyReview.source_id, DailyReview.source_created_at,
            DailyReview.day, DailyReview.title, DailyReview.status,
            DailyReview.actual_minutes, DailyReview.outside_schedule,
        ).where(DailyReview.id.in_(latest_ids)))

    @staticmethod
    def _deferred_tasks(day):
        # Una fecha propuesta puede estar a más de 28 días. Respetamos la última
        # decisión de cada tarea, aunque su revisión quede fuera de la ventana estadística.
        later = aliased(DailyReview)
        superseded = select(later.id).where(
            later.user_id == DailyReview.user_id, later.kind == DailyReview.kind,
            later.source_id == DailyReview.source_id,
            later.source_created_at == DailyReview.source_created_at, later.day <= day,
            or_(later.day > DailyReview.day,
                (later.day == DailyReview.day) & (later.revision > DailyReview.revision)),
        ).exists()
        return set(db.session.execute(select(
            DailyReview.source_id, DailyReview.source_created_at,
        ).where(
            DailyReview.user_id == current_user_id(), DailyReview.kind == "task",
            DailyReview.day <= day, DailyReview.status == "rescheduled",
            DailyReview.proposed_date > day, ~superseded,
        )))

    @staticmethod
    def opportunities(day, routine, now, items, blocks, focus=None):
        has_window, slots = detect_slots(day, routine, now, blocks)
        estimates, insights = history_signals(DailyService._recent_observations(day), day)
        if slots:
            seen = {i.source_id for i in items if i.kind == "task"}
            undated = db.session.scalars(owned_query(Task).where(
                Task.due_date.is_(None), Task.status == "pending",
            ))
            pending = [*items, *(_task_item(task) for task in undated if task.id not in seen)]
            deferred = DailyService._deferred_tasks(day)
            candidates = []
            for item in pending:
                if item.review or item.source_done:
                    continue
                if item.kind == "task" and (item.source_id, item.source_created_at) in deferred:
                    continue
                key = (item.kind, item.source_id, item.source_created_at)
                if item.estimated_minutes:
                    duration, basis = item.estimated_minutes, "duración indicada por ti"
                elif key in estimates:
                    duration, count = estimates[key]
                    basis = f"mediana de {count} duraciones registradas"
                else:
                    continue
                candidates.append(Candidate(
                    item.kind, item.source_id, item.title, duration, basis,
                    item.original_date, item.priority,
                ))
            slots = recommend(
                slots, candidates, day, focus.focus if focus else None,
                (focus.rest_minutes or 0) if focus else 0,
            )
        return {"has_window": has_window, "slots": slots, "insights": insights,
                "total_minutes": sum(slot["minutes"] for slot in slots)}

    @staticmethod
    def record(day, kind, source_id, data):
        today = RoutineService.local_now().date()
        if day > today:
            raise ValidationError("La revisión solo admite fechas de hoy o anteriores.")
        if kind not in {"task", "habit"}:
            raise ValidationError("El tipo de actividad no es válido.")
        source = owned_or_404(Task if kind == "task" else Habit, source_id)
        item = next((item for item in DailyService.items(day)
                     if item.kind == kind and item.source_id == source_id), None)
        if item is None:
            raise ValidationError("Esta actividad no está prevista para ese día.")
        status, reason = data.get("status"), data.get("reason") or None
        if status not in STATUSES:
            raise ValidationError("Selecciona cómo terminó la actividad.")
        note = short_note(data.get("note"))
        if status != "performed" and reason not in REASONS:
            raise ValidationError("Selecciona el motivo para continuar.")
        if status != "performed" and reason == "other" and not note:
            raise ValidationError("Escribe una breve explicación para el otro motivo.")
        proposed = optional_date(data.get("proposed_date"), "La fecha propuesta")
        if status == "rescheduled" and (not proposed or proposed <= day):
            raise ValidationError("La nueva fecha propuesta debe ser posterior al día revisado.")
        try:
            expected = int(data.get("revision", "0"))
        except ValueError as exc:
            raise ValidationError("Recarga la revisión e inténtalo de nuevo.") from exc
        previous = item.review
        if expected != (previous.revision if previous else 0):
            raise ValidationError("La revisión cambió en otra pestaña. Recarga antes de guardar.")
        routine = RoutineService.get()
        review = DailyReview(
            user_id=current_user_id(), day=day, kind=kind, source_id=source_id,
            revision=expected + 1, title=item.title, status=status,
            source_created_at=source.created_at,
            original_date=previous.original_date if previous else item.original_date,
            timezone_name=routine.timezone_name if routine else "UTC",
            reason=reason if status != "performed" else None, note=note,
            planned_minutes=optional_minutes(data.get("planned_minutes")),
            actual_minutes=optional_minutes(data.get("actual_minutes")),
            outside_schedule=data.get("outside_schedule") == "on",
            proposed_date=proposed if status == "rescheduled" else None,
        )
        if review.outside_schedule and status != "performed":
            raise ValidationError("Fuera de horario solo aplica a actividades realizadas.")
        db.session.add(review)
        with db.session.no_autoflush:
            if kind == "task":
                later = db.session.scalar(select(DailyReview.id).where(
                    DailyReview.user_id == current_user_id(), DailyReview.kind == kind,
                    DailyReview.source_id == source_id,
                    DailyReview.source_created_at == source.created_at,
                    DailyReview.day > day,
                ).limit(1))
                # Corregir el lunes no debe deshacer lo completado el martes.
                if later is None:
                    TaskService.set_completion(source, status == "performed", commit=False)
            else:
                HabitService.set_checkin(
                    source, day, status == "performed", commit=False, today=today
                )
        try:
            db.session.commit()
        except IntegrityError as exc:
            db.session.rollback()
            raise ValidationError("Ya se guardó otra versión. Recarga la revisión.") from exc
        return review

    @staticmethod
    def week(start):
        end = start + timedelta(days=6)
        latest = list(DailyService.latest(DailyService.records(start, end)).values())
        counts = Counter(row.status for row in latest)
        reasons = Counter(row.reason for row in latest if row.reason)
        days = [{"date": start + timedelta(days=i), "records": [
            row for row in latest if row.day == start + timedelta(days=i)
        ]} for i in range(7)]
        paired = [r for r in latest if r.planned_minutes is not None
                  and r.actual_minutes is not None]
        return {
            "start": start, "end": end, "days": days, "counts": counts,
            "reasons": reasons, "total": len(latest), "paired": len(paired),
            "time_difference": sum(r.actual_minutes - r.planned_minutes for r in paired),
        }
