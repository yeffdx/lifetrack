import calendar
from datetime import date

from flask import Blueprint, render_template, request
from sqlalchemy.orm import selectinload

from app.analytics import dashboard_metrics
from app.extensions import db
from app.models import Goal, Habit, Task
from app.security import owned_query

main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def dashboard():
    tasks = list(db.session.scalars(owned_query(Task)))
    habits = list(db.session.scalars(
        owned_query(Habit).options(selectinload(Habit.checkins))
    ))
    goals = list(db.session.scalars(owned_query(Goal)))
    recent_tasks = sorted(tasks, key=lambda task: task.created_at, reverse=True)[:6]
    return render_template(
        "dashboard.html", metrics=dashboard_metrics(tasks, habits, goals),
        recent_tasks=recent_tasks, habits=habits,
    )


@main_bp.get("/calendar")
def calendar_view():
    today = date.today()
    try:
        year = int(request.args.get("year", today.year))
        month = int(request.args.get("month", today.month))
        if not 1 <= month <= 12 or not 1900 <= year <= 2100:
            raise ValueError
        current = date(year, month, 1)
    except ValueError:
        current = today.replace(day=1)
    year, month = current.year, current.month
    month_end = current.replace(day=calendar.monthrange(year, month)[1])
    tasks = list(db.session.scalars(owned_query(Task).where(
        Task.due_date.between(current, month_end)
    )))
    habits = list(db.session.scalars(owned_query(Habit).where(
        Habit.active.is_(True)
    ).options(selectinload(Habit.checkins))))
    goals = list(db.session.scalars(owned_query(Goal).where(
        Goal.target_date.between(current, month_end)
    )))
    events: dict[date, list[dict]] = {}
    for task in tasks:
        events.setdefault(task.due_date, []).append({
            "kind": "task", "label": task.title, "done": task.status == "completed",
        })
    for habit in habits:
        completed_days = {item.checkin_date for item in habit.checkins if item.completed}
        for week in calendar.monthcalendar(year, month):
            for day_number in week:
                if day_number:
                    day = date(year, month, day_number)
                    if habit.scheduled_on(day):
                        events.setdefault(day, []).append({
                            "kind": "habit", "label": habit.name,
                            "done": day in completed_days,
                        })
    for goal in goals:
        events.setdefault(goal.target_date, []).append({
            "kind": "goal", "label": goal.title, "done": goal.status == "completed",
        })
    previous = (current.replace(day=1) - date.resolution).replace(day=1)
    next_month = (current.replace(day=28) + date.resolution * 4).replace(day=1)
    agenda = sorted(
        (day, items) for day, items in events.items()
        if current <= day <= month_end
    )
    return render_template(
        "calendar.html", current=current,
        weeks=calendar.monthcalendar(year, month), events=events,
        previous=previous, next_month=next_month, today=today, agenda=agenda,
    )
