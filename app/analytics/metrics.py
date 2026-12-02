"""Data transformations used by the dashboard and analysis screen."""
from __future__ import annotations

import pandas as pd

from app.clock import account_zone
from app.models import Goal, Habit, Task
from .functional import habit_stats
from .rules import build_facts, recommendations


def _task_frame(tasks: list[Task]) -> pd.DataFrame:
    rows = [
        {"id": task.id, "status": task.status, "created_at": task.created_at,
         "completed_at": task.completed_at, "due_date": task.due_date}
        for task in tasks
    ]
    frame = pd.DataFrame(rows)
    if frame.empty:
        return pd.DataFrame(columns=["id", "status", "created_at", "completed_at", "due_date"])
    for column in ("created_at", "completed_at", "due_date"):
        frame[column] = pd.to_datetime(frame[column], errors="coerce")
    # Agrupar por fecha local evita contar una finalización nocturna al día siguiente.
    frame["completed_at"] = (
        frame["completed_at"].dt.tz_localize("UTC").dt.tz_convert(account_zone()).dt.tz_localize(None)
    )
    return frame


def build_analysis(tasks: list[Task], habits: list[Habit], goals: list[Goal]) -> dict:
    """Produces trace-ready data strictly from persisted records, never synthetic rows."""
    frame = _task_frame(tasks)
    completion_series: list[dict] = []
    activity_series: list[dict] = []
    weekly_series: list[dict] = []
    monthly_series: list[dict] = []
    period_comparison = None
    if not frame.empty:
        completed = frame.dropna(subset=["completed_at"]).copy()
        if not completed.empty:
            completed["day"] = completed["completed_at"].dt.date.astype(str)
            completion_series = [
                {"date": str(key), "count": int(value)}
                for key, value in completed.groupby("day").size().items()
            ]
            completed["week"] = completed["completed_at"].dt.to_period("W")
            weekly = completed.groupby("week").size()
            weekly_series = [
                {"period": str(key), "count": int(value)} for key, value in weekly.items()
            ]
            completed["month"] = completed["completed_at"].dt.to_period("M")
            monthly_series = [
                {"period": str(key), "count": int(value)}
                for key, value in completed.groupby("month").size().items()
            ]
            if len(weekly) >= 2:
                previous, latest = int(weekly.iloc[-2]), int(weekly.iloc[-1])
                period_comparison = {
                    "previous": previous, "latest": latest,
                    "difference": latest - previous,
                }
            completed["weekday"] = completed["completed_at"].dt.day_name()
            activity_series = [
                {"day": str(key), "count": int(value)}
                for key, value in completed.groupby("weekday", sort=False).size().items()
            ]
    summaries = [
        {"name": habit.name, **habit_stats(habit)}
        for habit in habits if habit.active
    ]
    goal_series = []
    for goal in goals:
        goal_series.append({
            "name": goal.title,
            "dates": [update.recorded_at.isoformat() for update in goal.updates],
            "values": [update.value for update in goal.updates], "unit": goal.unit,
        })
    return {
        "task_completion": completion_series,
        "weekly_completion": weekly_series,
        "monthly_completion": monthly_series,
        "period_comparison": period_comparison,
        "activity": activity_series,
        "habits": summaries,
        "goals": goal_series,
        "recommendations": recommendations(build_facts(frame, summaries)),
    }
