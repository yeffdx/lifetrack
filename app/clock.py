"""Fechas de planificación en la zona de la cuenta. Las marcas persistidas son UTC."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import g, has_app_context, has_request_context, request


def utc_now():
    clock = getattr(g, "demo_clock", None) if has_app_context() else None
    if clock is not None and clock.instant_utc is not None:
        return clock.instant_utc.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def account_zone(routine=None):
    if routine is None and has_app_context() and getattr(g, "user", None):
        from app.extensions import db
        from app.models import Routine

        if has_request_context() and "lifetrack.zone" in request.environ:
            return request.environ["lifetrack.zone"]
        routine = db.session.get(Routine, g.user.id)
    zone = ZoneInfo(routine.timezone_name if routine else "UTC")
    if has_request_context():
        request.environ["lifetrack.zone"] = zone
    return zone


def local_now(routine=None, now=None):
    return (now or utc_now()).astimezone(account_zone(routine))


def local_today():
    return local_now().date()
