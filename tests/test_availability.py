from datetime import date, datetime, time, timedelta, timezone
from random import Random
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.analytics.availability import Candidate, detect_slots, free_intervals, recommend
from app.extensions import db
from app.models import DailyReview, Habit, Task, User
from app.security import current_user_id
from app.services.daily import DailyService


DAY = date(2026, 11, 23)
NOW = datetime.combine(DAY, time(8), timezone.utc)


def block(kind, start, end, day=DAY):
    return SimpleNamespace(day=day, kind=kind, start_time=time.fromisoformat(start),
                           end_time=time.fromisoformat(end))


def test_interval_sweep_matches_a_minute_grid():
    rng = Random(79)
    for _ in range(160):
        groups = [[tuple(sorted(rng.sample(range(70), 2))) for _ in range(rng.randrange(8))]
                  for _ in range(2)]
        declared, occupied = [{m for a, b in spans for m in range(a, b)} for spans in groups]
        slots = free_intervals(*groups)
        assert {m for a, b in slots for m in range(a, b)} == declared - occupied
        assert all(earlier[1] < later[0] for earlier, later in zip(slots, slots[1:]))


def test_confirmed_window_clock_and_overlapping_exceptions():
    routine = SimpleNamespace(weekdays="0,1", available_start=time(8), available_end=time(9),
                              availability_confirmed=False)
    assert detect_slots(DAY, routine, NOW, []) == (False, [])
    routine.availability_confirmed = True
    blocks = [block("available", "08:45", "09:30"), block("busy", "08:10", "08:20"),
              block("rest", "08:15", "08:25"), block("busy", "08:25", "08:30"),
              block("busy", "08:00", "10:00", DAY + timedelta(days=1))]
    confirmed, slots = detect_slots(DAY, routine, NOW.replace(second=10), blocks)
    assert confirmed
    assert [(s["start"], s["end"], s["minutes"]) for s in slots] == [
        ("08:01", "08:10", 9), ("08:30", "09:30", 60),
    ]
    assert detect_slots(DAY, routine, NOW.replace(hour=10), blocks) == (True, [])


@pytest.mark.parametrize(("day", "start", "end", "minutes"), [
    (date(2026, 3, 8), "01:30", "03:30", [60]),  # La hora 02 no existió.
    (date(2026, 3, 8), "02:10", "02:40", []),
    (date(2026, 11, 1), "01:15", "01:45", [30, 30]),
    (date(2026, 11, 1), "00:30", "02:30", [180]),
    (date(1900, 1, 1), "09:00", "09:30", [30]),
])
def test_dst_slots_use_elapsed_minutes(day, start, end, minutes):
    zone = ZoneInfo("America/New_York")
    now = datetime.combine(day, time.min, zone)
    _, slots = detect_slots(day, None, now, [block("available", start, end, day)])
    assert [s["minutes"] for s in slots] == minutes
    if len(slots) == 2:
        assert slots[0]["start"] != slots[1]["start"]


def test_recommendations_only_use_fitting_distinct_candidates_and_keep_break():
    slots = [{"minutes": 30, "suggestion": None}, {"minutes": 15, "suggestion": None},
             {"minutes": 10, "suggestion": None}]
    candidates = [
        Candidate("habit", 1, "Lectura", 10, "mediana", DAY, None),
        Candidate("task", 2, "Preparar material", 20, "indicada", DAY, "high"),
        Candidate("task", 3, "Informe", 30, "indicada", DAY, "high"),
    ]
    chosen = recommend(slots, candidates, DAY, focus="task", rest=5)
    assert [s["suggestion"] and s["suggestion"]["title"] for s in chosen] == [
        "Preparar material", "Lectura", None,
    ]
    assert "coincide con tu enfoque" in chosen[0]["suggestion"]["reason"]
    assert all(s["suggestion"] is None for s in slots)
    tie = [Candidate("task", 2, "Tarea", 10, "indicada", DAY, "medium"), candidates[0]]
    assert recommend(slots[:1], tie, DAY, focus="task")[0]["suggestion"]["kind"] == "task"
    assert recommend(slots[:1], tie, DAY, focus="habit")[0]["suggestion"]["kind"] == "habit"


def opportunities(blocks, focus=None):
    return DailyService.opportunities(DAY, None, NOW, DailyService.items(DAY, today=DAY),
                                      blocks, focus=focus)


def review(source, day, status, revision=1, **kwargs):
    kind, title = ("task", source.title) if isinstance(source, Task) else ("habit", source.name)
    db.session.add(DailyReview(user_id=source.user_id, source_id=source.id,
                               source_created_at=source.created_at, kind=kind,
                               title=title, day=day, timezone_name="UTC",
                               status=status, revision=revision, **kwargs))


def test_uses_latest_observations_of_same_habit_and_ignores_absent_days(app):
    habit = Habit(user_id=current_user_id(), name="Caminar", start_date=DAY - timedelta(days=30))
    db.session.add(habit)
    db.session.flush()
    for days_ago in range(1, 7):
        review(habit, DAY - timedelta(days=days_ago), "performed",
               actual_minutes=70 if days_ago == 1 else 20, outside_schedule=days_ago <= 3)
    review(habit, DAY - timedelta(days=7), "performed", actual_minutes=400)
    review(habit, DAY - timedelta(days=7), "skipped", revision=2)
    review(habit, DAY - timedelta(days=29), "performed", actual_minutes=140)
    review(habit, DAY + timedelta(days=1), "performed", actual_minutes=140)
    db.session.commit()
    blocks = [block("available", "12:00", "12:25")]
    result = opportunities(blocks)
    assert result["total_minutes"] == 25
    chosen = result["slots"][0]["suggestion"]
    assert chosen["minutes"] == 20 and "6 duraciones" in chosen["reason"]
    assert any("170 min de hábitos" in insight for insight in result["insights"])
    assert any("en 3 días" in insight for insight in result["insights"])
    assert any("70 min" in insight and "5 registros" in insight for insight in result["insights"])
    review(habit, DAY, "skipped")
    db.session.commit()
    assert opportunities(blocks)["slots"][0]["suggestion"] is None


def test_undated_tasks_cold_start_and_deferrals(app):
    owner = current_user_id()
    other = User(username="otra", password_hash="unused-in-fixture")
    db.session.add(other)
    db.session.flush()
    task = Task(user_id=owner, title="Voluntaria", estimated_minutes=20)
    urgent = Task(user_id=owner, title="Vencida", due_date=DAY - timedelta(days=40),
                  priority="high", estimated_minutes=20)
    db.session.add_all([task, urgent, Task(user_id=owner, title="Sin tiempo", priority="high"),
                        Task(user_id=other.id, title="Ajena", estimated_minutes=10)])
    db.session.flush()
    review(urgent, DAY - timedelta(days=40), "rescheduled", proposed_date=DAY + timedelta(days=2))
    db.session.commit()
    blocks = [block("available", "12:00", "12:30")]
    assert task.id not in [i.source_id for i in DailyService.items(DAY, today=DAY)]
    result = opportunities(blocks)
    assert result["slots"][0]["suggestion"]["title"] == "Voluntaria"
    assert not result["insights"]
    review(urgent, DAY - timedelta(days=40), "skipped", revision=2)
    db.session.commit()
    assert opportunities(blocks)["slots"][0]["suggestion"]["title"] == "Vencida"
    focus = SimpleNamespace(rest_minutes=15, focus="task")
    assert opportunities(blocks, focus=focus)["slots"][0]["suggestion"] is None
