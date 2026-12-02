import calendar
from datetime import date

from flask import Blueprint, render_template, request
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.analytics.dashboard import dashboard_counts
from app.clock import local_today
from app.extensions import db
from app.models import Goal, Habit, HabitCheckin, Task
from app.security import current_user_id, owned_query

main_bp = Blueprint("main", __name__)
MONTHS = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


@main_bp.get("/")
def dashboard():
    task_counts = dict(db.session.execute(owned_query(Task).with_only_columns(
        Task.status, func.count(),
    ).group_by(Task.status)).all())
    recent_tasks = db.session.execute(owned_query(Task).with_only_columns(
        Task.title, Task.due_date, Task.status,
    ).order_by(Task.created_at.desc(), Task.id.desc()).limit(6)).all()
    habits = db.session.scalars(owned_query(Habit).where(
        Habit.active.is_(True),
    ).options(selectinload(Habit.checkins))).all()
    active_goals = db.session.scalar(owned_query(Goal).with_only_columns(
        func.count(Goal.id),
    ).where(Goal.status == "active"))
    return render_template(
        "dashboard.html", metrics=dashboard_counts(task_counts, habits, active_goals),
        recent_tasks=recent_tasks, habits=habits,
    )


@main_bp.get("/calendar")
def calendar_view():
    today = local_today()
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
    tasks = db.session.execute(owned_query(Task).with_only_columns(
        Task.title, Task.due_date, Task.status,
    ).where(
        Task.due_date.between(current, month_end)
    )).all()
    habits = db.session.scalars(owned_query(Habit).where(
        Habit.active.is_(True), Habit.start_date <= month_end,
    )).all()
    completed = set(db.session.execute(select(
        HabitCheckin.habit_id, HabitCheckin.checkin_date,
    ).join(Habit).where(
        Habit.user_id == current_user_id(), Habit.active.is_(True),
        HabitCheckin.completed.is_(True), HabitCheckin.checkin_date.between(current, month_end),
    )).all()) if habits else set()
    goals = db.session.execute(owned_query(Goal).with_only_columns(
        Goal.title, Goal.target_date, Goal.status,
    ).where(
        Goal.target_date.between(current, month_end)
    )).all()
    weeks = calendar.monthcalendar(year, month)
    dates = [current.replace(day=number) for week in weeks for number in week if number]
    events: dict[date, list[dict]] = {}
    for task in tasks:
        events.setdefault(task.due_date, []).append({
            "kind": "task", "label": task.title, "done": task.status == "completed",
        })
    for habit in habits:
        for day in dates:
            if habit.scheduled_on(day):
                events.setdefault(day, []).append({
                    "kind": "habit", "label": habit.name, "done": (habit.id, day) in completed,
                })
    for goal in goals:
        events.setdefault(goal.target_date, []).append({
            "kind": "goal", "label": goal.title, "done": goal.status == "completed",
        })
    previous = current - date.resolution if current > date(1900, 1, 1) else None
    next_month = month_end + date.resolution if month_end < date(2100, 12, 31) else None
    return render_template(
        "calendar.html", current=current,
        weeks=weeks, events=events, month_name=MONTHS[month - 1],
        previous=previous, next_month=next_month, today=today, agenda=sorted(events.items()),
    )
