from collections import Counter
from statistics import fmean

from app.clock import local_today
from .functional import habit_stats


def dashboard_counts(task_counts, active_habits, active_goals):
    total = sum(task_counts.values())
    completed = task_counts.get("completed", 0)
    today = local_today()
    summaries = [habit_stats(habit, today=today) for habit in active_habits]
    rates = [summary["percent"] for summary in summaries if summary["scheduled"]]
    return {
        "pending_tasks": total - completed,
        "completed_tasks": completed,
        "task_completion": round(completed / total * 100, 1) if total else None,
        "active_habits": len(summaries),
        "habit_completion": round(fmean(rates), 1) if rates else None,
        "active_goals": active_goals,
    }


def dashboard_metrics(tasks, habits, goals):
    return dashboard_counts(
        Counter(task.status for task in tasks), [habit for habit in habits if habit.active],
        sum(goal.status == "active" for goal in goals),
    )
