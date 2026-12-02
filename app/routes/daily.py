from datetime import date, timedelta

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.csrf import require_csrf
from app.extensions import db
from app.services.daily import DailyService, REASONS, STATUSES
from app.services.routine import RoutineService, WEEKDAYS
from app.services.schedule import BLOCK_KINDS, QUICK_MINUTES, ScheduleService
from app.services.validation import ValidationError

daily_bp = Blueprint("daily", __name__)


def selected_day(today):
    try:
        day = date.fromisoformat(request.args.get("day", today.isoformat()))
        if not 1900 <= day.year <= 2100 or day > today:
            raise ValueError
    except ValueError as exc:
        raise ValidationError("Elige una fecha válida que no sea futura.") from exc
    return day


@daily_bp.get("/today")
def today():
    routine = RoutineService.get()
    now = RoutineService.local_now(routine)
    try:
        day = selected_day(now.date())
    except ValidationError as exc:
        flash(str(exc), "error")
        return redirect(url_for("daily.today"))
    return render_day(day, routine, now)


def render_day(day, routine, now, block_values=None):
    items = DailyService.items(day, today=now.date())
    blocks = ScheduleService.for_day(day) if day == now.date() else []
    opportunities = DailyService.opportunities(
        day, routine, now, items, blocks, focus=g.user.focus_preference
    ) if day == now.date() else None
    reviewed = sum(item.review is not None for item in items)
    return render_template(
        "daily/today.html", day=day, today=now.date(), items=items, routine=routine,
        reminder=bool(routine and now.time() >= routine.review_time and reviewed < len(items)),
        reviewed=reviewed, opportunities=opportunities, blocks=blocks,
        block_kinds=BLOCK_KINDS, quick_minutes=QUICK_MINUTES, block_values=block_values,
    )


@daily_bp.post("/today/blocks")
@require_csrf
def add_block():
    routine = RoutineService.get()
    now = RoutineService.local_now(routine)
    try:
        ScheduleService.add(request.form, now)
    except ValidationError as exc:
        flash(str(exc), "error")
        return render_day(now.date(), routine, now, block_values=request.form), 400
    return redirect(url_for("daily.today", _anchor="free-time"))


@daily_bp.post("/today/blocks/<int:block_id>/delete")
@require_csrf
def remove_block(block_id):
    ScheduleService.remove(block_id)
    return redirect(url_for("daily.today", _anchor="free-time"))


@daily_bp.get("/routine")
def routine():
    profile = RoutineService.get()
    step = 2 if request.args.get("step") == "2" and profile else 1
    return render_template(
        "daily/routine.html", step=step, routine=profile,
        values=None, weekdays=WEEKDAYS, has_errors=False,
    )


@daily_bp.post("/routine/<int:step>")
@require_csrf
def save_routine(step):
    if step not in (1, 2):
        return redirect(url_for("daily.routine"))
    try:
        RoutineService.save(request.form, step)
    except ValidationError as exc:
        db.session.rollback()
        flash(str(exc), "error")
        return render_template(
            "daily/routine.html", step=step, routine=RoutineService.get(),
            values=request.form, weekdays=WEEKDAYS, has_errors=True,
        ), 400
    if step == 1:
        flash("Horario guardado. Lo demás es opcional.", "success")
        return redirect(url_for("daily.routine", step=2))
    flash("Tu rutina se ha actualizado.", "success")
    return redirect(url_for("daily.today"))


@daily_bp.route("/review/<day>/<kind>/<int:source_id>", methods=["GET", "POST"])
def review(day, kind, source_id):
    if request.method == "POST":
        return save_review(day, kind, source_id)
    return review_page(day, kind, source_id)


def review_page(day_text, kind, source_id, values=None, status=200):
    from flask import abort

    try:
        day = date.fromisoformat(day_text)
        if day > RoutineService.local_now().date():
            raise ValueError
    except ValueError:
        abort(404)
    items = DailyService.items(day)
    item = next((item for item in items
                 if item.kind == kind and item.source_id == source_id), None)
    if item is None:
        abort(404)
    from app.models import Habit, Task
    from app.security import owned_or_404

    source = owned_or_404(Task if kind == "task" else Habit, source_id)
    history = [r for r in DailyService.records(day, day)
               if r.kind == kind and r.source_id == source_id
               and r.source_created_at == source.created_at]
    return render_template(
        "daily/review.html", day=day, item=item, history=history, values=values,
        reasons=REASONS, statuses=STATUSES, has_errors=status == 400,
    ), status


@require_csrf
def save_review(day, kind, source_id):
    from flask import abort

    try:
        parsed = date.fromisoformat(day)
    except ValueError:
        abort(404)
    try:
        DailyService.record(parsed, kind, source_id, request.form)
    except ValidationError as exc:
        db.session.rollback()
        flash(str(exc), "error")
        return review_page(day, kind, source_id, values=request.form, status=400)
    flash("Revisión guardada.", "success")
    return redirect(url_for("daily.today", day=day))


@daily_bp.get("/week")
def week():
    today = RoutineService.local_now().date()
    try:
        day = selected_day(today)
    except ValidationError as exc:
        flash(str(exc), "error")
        return redirect(url_for("daily.week"))
    start = day - timedelta(days=day.weekday())
    return render_template(
        "daily/week.html", summary=DailyService.week(start), reasons=REASONS,
        statuses=STATUSES, today=today,
        previous=start - timedelta(days=7), following=start + timedelta(days=7),
    )
