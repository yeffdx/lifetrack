from datetime import date

from app.analytics.functional import (
    completion_flags, current_streak, date_range, habit_summary, max_streak, percent,
    scheduled_days,
)

MONDAY = date(2026, 11, 2)
SUNDAY = date(2026, 11, 8)


def test_date_range_includes_both_ends():
    days = list(date_range(MONDAY, SUNDAY))
    assert len(days) == 7
    assert days[0] == MONDAY and days[-1] == SUNDAY


def test_scheduled_days_filters_with_predicate():
    on_weekdays = lambda day: day.weekday() in {0, 2, 4}
    assert scheduled_days(MONDAY, SUNDAY, on_weekdays) == [
        date(2026, 11, 2), date(2026, 11, 4), date(2026, 11, 6),
    ]


def test_streaks_from_flags():
    flags = [True, True, False, True, True, True]
    assert max_streak(flags) == 3
    assert current_streak(flags) == 3
    assert current_streak([True, False]) == 0
    assert max_streak([]) == 0


def test_completion_flags_and_percent():
    days = [MONDAY, date(2026, 11, 3)]
    assert completion_flags(days, {MONDAY}) == [True, False]
    assert percent(5, 6) == 83.3
    assert percent(0, 0) == 0.0


def test_habit_summary_ignores_days_not_scheduled():
    on_weekdays = lambda day: day.weekday() in {0, 2, 4}
    completed = {date(2026, 11, 2), date(2026, 11, 4), date(2026, 11, 6)}
    summary = habit_summary(MONDAY, SUNDAY, on_weekdays, completed)
    assert summary == {
        "scheduled": 3, "completed": 3, "percent": 100.0,
        "current_streak": 3, "max_streak": 3,
    }


def test_habit_summary_before_start_is_empty():
    summary = habit_summary(SUNDAY, MONDAY, lambda day: True, set())
    assert summary["scheduled"] == 0 and summary["max_streak"] == 0
