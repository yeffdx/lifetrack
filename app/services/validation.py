from datetime import date


class ValidationError(ValueError):
    pass


def required_text(value: str | None, field: str, limit: int) -> str:
    value = (value or "").strip()
    if not value:
        raise ValidationError(f"Completa {field[0].lower()}{field[1:]}.")
    if len(value) > limit:
        raise ValidationError(f"{field} supera el máximo de {limit} caracteres.")
    return value


def optional_date(value: str | None, field: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(f"{field} no tiene una fecha válida.") from exc


def estimated_minutes(value: str | None) -> int | None:
    if value in (None, ""):
        return None
    try:
        minutes = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Indica una duración entera en minutos.") from exc
    if not 1 <= minutes <= 1440:
        raise ValidationError("La duración debe estar entre 1 y 1440 minutos.")
    return minutes
