"""Contrato pequeño para que D1 pueda ampliar el perfil después."""
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.extensions import db
from app.models import Routine
from app.security import current_user_id
from .validation import ValidationError

WEEKDAYS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")


def optional_minutes(value):
    if value in (None, ""):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Los minutos deben ser un número entero.") from exc
    if not 0 <= number <= 1440:
        raise ValidationError("Los minutos deben estar entre 0 y 1440.")
    return number


def short_note(value):
    value = (value or "").strip()
    if len(value) > 500:
        raise ValidationError("El texto no puede superar los 500 caracteres.")
    return value


def parse_time(value, required=False):
    if not value and not required:
        return None
    try:
        parsed = time.fromisoformat(value)
        if parsed.tzinfo is not None or parsed.second or parsed.microsecond:
            raise ValueError
        return parsed
    except (TypeError, ValueError) as exc:
        raise ValidationError("Revisa las horas indicadas.") from exc


class RoutineService:
    @staticmethod
    def get():
        return db.session.get(Routine, current_user_id())

    @staticmethod
    def local_now(routine=None, now=None):
        routine = routine if routine is not None else RoutineService.get()
        instant = now or datetime.now(timezone.utc)
        # Sin perfil usamos UTC y lo mostramos; no adivinamos la zona de la cuenta.
        return instant.astimezone(ZoneInfo(routine.timezone_name if routine else "UTC"))

    @staticmethod
    def save(data, step):
        routine = RoutineService.get()
        if step == 1:
            zone = (data.get("timezone_name") or "").strip()
            if not zone or len(zone) > 80:
                raise ValidationError("Indica una zona horaria válida.")
            try:
                ZoneInfo(zone)
            except (ValueError, ZoneInfoNotFoundError) as exc:
                raise ValidationError(
                    "Indica una zona horaria válida, por ejemplo America/Lima."
                ) from exc
            review_time = parse_time(data.get("review_time"), required=True)
            day_end = parse_time(data.get("day_end"), required=True)
            if routine is None:
                routine = Routine(user_id=current_user_id())
                db.session.add(routine)
            routine.timezone_name = zone
            routine.review_time = review_time
            routine.day_end = day_end
        else:
            if routine is None:
                raise ValidationError("Guarda primero los datos del paso 1.")
            start = parse_time(data.get("available_start"))
            end = parse_time(data.get("available_end"))
            if (start is None) != (end is None) or (start and start >= end):
                raise ValidationError("La franja debe tener inicio y fin, dentro del mismo día.")
            selected = data.getlist("weekdays")
            if any(day not in {str(i) for i in range(7)} for day in selected):
                raise ValidationError("Los días seleccionados no son válidos.")
            if start and not selected:
                raise ValidationError("Selecciona los días para esa franja.")
            routine.available_start, routine.available_end = start, end
            routine.weekdays = ",".join(sorted(set(selected)))
            routine.usual_activities = short_note(data.get("usual_activities"))
            routine.personal_goal = short_note(data.get("personal_goal"))
            routine.commute_minutes = optional_minutes(data.get("commute_minutes"))
        routine.updated_at = datetime.utcnow()
        db.session.commit()
        return routine
