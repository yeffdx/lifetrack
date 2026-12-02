from __future__ import annotations

from datetime import date, timedelta
from itertools import accumulate, takewhile
from typing import Callable, Iterable, Iterator

from app.clock import local_today

EMPTY_SUMMARY = {
    "scheduled": 0, "completed": 0, "percent": 0.0,
    "current_streak": 0, "max_streak": 0,
}


def date_range(start: date, end: date) -> Iterator[date]:
    return (start + timedelta(days=offset) for offset in range((end - start).days + 1))


def scheduled_days(start: date, end: date, is_scheduled: Callable[[date], bool]) -> list[date]:
    return list(filter(is_scheduled, date_range(start, end)))


def completion_flags(days: Iterable[date], completed: set[date]) -> list[bool]:
    return list(map(completed.__contains__, days))


def max_streak(flags: Iterable[bool]) -> int:
    runs = accumulate(flags, lambda run, done: run + 1 if done else 0, initial=0)
    return max(runs)


def current_streak(flags: list[bool]) -> int:
    return sum(1 for _ in takewhile(bool, reversed(flags)))


def percent(part: int, total: int) -> float:
    return round(part / total * 100, 1) if total else 0.0


def habit_summary(
    start: date, end: date, is_scheduled: Callable[[date], bool], completed: set[date],
) -> dict:
    if start > end:
        return dict(EMPTY_SUMMARY)
    scheduled = done = run = longest = 0
    # Un recorrido conserva solo los contadores, incluso en hábitos de varios años.
    for day in date_range(start, end):
        if is_scheduled(day):
            scheduled += 1
            if day in completed:
                done += 1
                run += 1
                longest = max(longest, run)
            else:
                run = 0
    return {
        "scheduled": scheduled,
        "completed": done,
        "percent": percent(done, scheduled),
        "current_streak": run,
        "max_streak": longest,
    }


def habit_stats(habit, end: date | None = None, today: date | None = None) -> dict:
    today = today or local_today()
    end = min(end or today, today)
    completed = {item.checkin_date for item in habit.checkins if item.completed}
    return habit_summary(habit.start_date, end, habit.scheduled_on, completed)
