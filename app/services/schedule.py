from datetime import timedelta, timezone

from sqlalchemy.dialects.sqlite import insert

from app.extensions import db
from app.models.daily import ScheduleBlock
from app.security import current_user_id, owned_or_404, owned_query
from .routine import parse_time
from .validation import ValidationError


BLOCK_KINDS = {"available": "Tiempo libre", "busy": "Compromiso", "rest": "Descanso"}
QUICK_MINUTES = (15, 30, 60)


class ScheduleService:
    @staticmethod
    def for_day(day):
        return list(db.session.scalars(owned_query(ScheduleBlock).where(
            ScheduleBlock.day == day
        ).order_by(ScheduleBlock.start_time, ScheduleBlock.end_time, ScheduleBlock.id)))

    @staticmethod
    def add(data, now):
        if data.get("day") != now.date().isoformat():
            raise ValidationError("Cambió la fecha. Revisa el día antes de guardar la franja.")
        if "quick_minutes" in data:
            duration = data["quick_minutes"]
            if duration not in {str(minutes) for minutes in QUICK_MINUTES}:
                raise ValidationError("Elige una de las duraciones disponibles.")
            # Redondear hacia arriba evita ofrecer como libre parte de un minuto pasado.
            instant = now.astimezone(timezone.utc)
            if instant.second or instant.microsecond:
                instant += timedelta(minutes=1)
            start = instant.replace(second=0, microsecond=0).astimezone(now.tzinfo)
            end = (start.astimezone(timezone.utc) + timedelta(minutes=int(duration))).astimezone(now.tzinfo)
            # Guardar una hora de pared de la primera vuelta la repetiría una hora después.
            repeated = any(t.fold == 0 and t.utcoffset() != t.replace(fold=1).utcoffset()
                           for t in (start, end))
            if end.date() != now.date() or start.utcoffset() != end.utcoffset() or repeated:
                raise ValidationError(
                    "La franja cruza medianoche o coincide con un cambio de hora. "
                    "Ajusta las horas en «Editar franjas de hoy»."
                )
            kind, start_time, end_time = "available", start.time(), end.time()
        else:
            kind = data.get("kind")
            if kind not in BLOCK_KINDS:
                raise ValidationError("Indica qué tipo de franja quieres guardar.")
            start_time = parse_time(data.get("start_time"), required=True)
            end_time = parse_time(data.get("end_time"), required=True)
            if start_time >= end_time:
                raise ValidationError("El final debe ser posterior al inicio, dentro del mismo día.")
        # Dos envíos iguales representan la misma declaración, incluso desde dos pestañas.
        db.session.execute(insert(ScheduleBlock).values(
            user_id=current_user_id(), day=now.date(), kind=kind,
            start_time=start_time, end_time=end_time,
        ).on_conflict_do_nothing(index_elements=["user_id", "day", "kind", "start_time", "end_time"]))
        db.session.commit()

    @staticmethod
    def remove(block_id):
        block = owned_or_404(ScheduleBlock, block_id)
        db.session.delete(block)
        db.session.commit()
