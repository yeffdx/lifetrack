from datetime import date, datetime, time, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.extensions import db
from app.models import DailyReview, Habit, Routine, Task
from app.services import HabitService, TaskService
from app.services.daily import DailyService
from app.services.routine import RoutineService
from app.services.validation import ValidationError
from conftest import TEST_PASSWORD


def create_task(client, title="Actividad de prueba", day=None):
    client.get("/today")
    day = day or RoutineService.local_now().date()
    client.post("/tasks/", data={"title": title, "due_date": day.isoformat()})
    return db.session.scalar(select(Task).where(Task.title == title))


def review_url(task, day=None):
    return f"/review/{day or task.due_date}/task/{task.id}"


def profile_data(**overrides):
    return {"timezone_name": "America/Lima", "review_time": "20:00",
            "day_end": "19:00", **overrides}


@pytest.mark.parametrize("path", ["/today", "/week", "/routine"])
def test_daily_pages_require_login_and_render_with_empty_states(client, app, path):
    assert app.test_client().get(path).location == "/auth/login"
    page = client.get(path)
    assert page.status_code == 200
    assert "mobile-tabs" in page.get_data(as_text=True)


def test_progressive_routine_persists_and_keeps_optional_fields(client):
    assert client.post("/routine/1", data=profile_data()).location == "/routine?step=2"
    assert client.post("/routine/2", data={
        "weekdays": ["0", "2"], "available_start": "17:00", "available_end": "18:00",
        "commute_minutes": "0", "usual_activities": "Clases", "personal_goal": "Leer",
    }).location == "/today"
    profile = RoutineService.get()
    assert profile.timezone_name == "America/Lima"
    assert profile.weekdays == "0,2"
    assert profile.commute_minutes == 0
    assert profile.available_start == time(17)
    assert "Clases" in client.get("/routine?step=2").get_data(as_text=True)
    assert client.post("/routine/1", data=profile_data(review_time="21:00")).status_code == 302
    assert RoutineService.get().usual_activities == "Clases"


@pytest.mark.parametrize("change", [
    {"timezone_name": "invented/zone"}, {"review_time": "25:00"},
    {"review_time": "20:00+03:00"}, {"day_end": ""},
])
def test_invalid_profile_does_not_partially_save(client, change):
    response = client.post("/routine/1", data=profile_data(**change))
    assert response.status_code == 400
    assert RoutineService.get() is None
    assert "data-error-summary" in response.get_data(as_text=True)


def test_optional_step_rejects_reversed_window_and_restores_input(client):
    client.post("/routine/1", data=profile_data())
    response = client.post("/routine/2", data={
        "available_start": "19:00", "available_end": "18:00", "weekdays": ["0"],
        "usual_activities": "Conservar mi respuesta",
    })
    assert response.status_code == 400
    assert "Conservar mi respuesta" in response.get_data(as_text=True)
    assert RoutineService.get().available_start is None


def test_timezone_changes_day_without_guessing_local_server_time(client):
    client.post("/routine/1", data=profile_data())
    instant = datetime(2026, 11, 26, 2, 0, tzinfo=timezone.utc)
    assert RoutineService.local_now(now=instant).date() == date(2026, 11, 25)
    client.post("/routine/1", data=profile_data(timezone_name="America/New_York"))
    assert RoutineService.local_now(now=datetime(2026, 3, 8, 7, tzinfo=timezone.utc)).hour == 3


def test_quick_check_is_real_and_duplicate_submit_does_not_duplicate_history(client):
    task = create_task(client)
    path = review_url(task)
    assert client.get(path).status_code == 200
    data = {"status": "performed", "revision": "0"}
    assert client.post(path, data=data).status_code == 302
    assert task.status == "completed"
    assert len(task.events) == 1
    assert client.post(path, data=data).status_code == 400
    assert db.session.scalar(select(func.count(DailyReview.id))) == 1
    assert DailyService.week(RoutineService.local_now().date())["counts"]["performed"] == 1


def test_corrections_preserve_history_and_original_plan(client):
    task = create_task(client)
    day = task.due_date
    path = review_url(task)
    client.post(path, data={"status": "performed", "revision": "0"})
    response = client.post(path, data={
        "status": "rescheduled", "revision": "1", "reason": "commute",
        "proposed_date": (day + timedelta(days=1)).isoformat(), "note": "Se alargó el viaje",
        "planned_minutes": "30", "actual_minutes": "0",
    })
    assert response.status_code == 302
    rows = DailyService.records(day, day)
    assert [r.status for r in rows] == ["performed", "rescheduled"]
    assert task.due_date == day
    assert task.status == "pending"
    assert [e.event_type for e in task.events] == ["completed", "reopened"]
    assert rows[-1].planned_minutes == 30 and rows[-1].actual_minutes == 0
    assert rows[0].planned_minutes is None
    summary = DailyService.week(day)
    assert summary["total"] == 1
    assert summary["time_difference"] == -30
    assert summary["reasons"]["commute"] == 1
    assert "Versión 1" in client.get(path).get_data(as_text=True)


@pytest.mark.parametrize("data", [
    {"status": "skipped"},
    {"status": "skipped", "reason": "fake"},
    {"status": "skipped", "reason": "other"},
    {"status": "rescheduled", "reason": "commute"},
    {"status": "performed", "actual_minutes": "NaN"},
    {"status": "performed", "actual_minutes": "-1"},
    {"status": "performed", "planned_minutes": "1.5"},
    {"status": "skipped", "reason": "rest_health", "outside_schedule": "on"},
])
def test_invalid_review_is_atomic_and_preserves_user_input(client, data):
    task = create_task(client)
    response = client.post(review_url(task), data={"revision": "0", **data})
    assert response.status_code == 400
    assert task.status == "pending"
    assert db.session.scalar(select(func.count(DailyReview.id))) == 0


def test_habit_review_updates_existing_checkin_idempotently(client):
    client.post("/habits/", data={"name": "Leer", "frequency": "daily"})
    habit = db.session.scalar(select(Habit))
    day = RoutineService.local_now().date()
    path = f"/review/{day}/habit/{habit.id}"
    assert client.post(path, data={"status": "performed", "revision": "0"}).status_code == 302
    assert HabitService.stats(habit)["completed"] == 1
    assert client.post(path, data={
        "status": "skipped", "reason": "rest_health", "revision": "1",
    }).status_code == 302
    assert len(habit.checkins) == 1
    assert HabitService.stats(habit)["completed"] == 0


def test_dates_unplanned_activities_and_foreign_ids_are_rejected(client, app):
    task = create_task(client)
    day = RoutineService.local_now().date()
    future = day + timedelta(days=1)
    assert client.get(f"/review/{future}/task/{task.id}").status_code == 404
    assert client.get("/today?day=not-a-date").status_code == 302
    assert client.get("/review/invalid/task/1").status_code == 404
    assert client.get(f"/review/{day}/task/999999").status_code == 404
    other = app.test_client()
    other.post("/auth/register", data={
        "username": "another_user", "password": TEST_PASSWORD,
        "confirm_password": TEST_PASSWORD,
    })
    assert other.get(review_url(task)).status_code == 404
    assert other.post(review_url(task), data={"status": "performed"}).status_code == 404
    assert "Actividad de prueba" not in other.get("/today").get_data(as_text=True)


def test_review_history_survives_source_deletion_and_id_reuse(client):
    task = create_task(client)
    old_id = task.id
    day = task.due_date
    client.post(review_url(task), data={"status": "performed", "revision": "0"})
    client.post(f"/tasks/{old_id}/delete")
    replacement = create_task(client, title="Otra actividad", day=day)
    assert replacement.id == old_id  # SQLite puede reutilizar la clave borrada.
    item = next(i for i in DailyService.items(day) if i.source_id == replacement.id)
    assert item.review is None
    assert "Actividad de prueba" in client.get("/week").get_data(as_text=True)


def test_new_forms_enforce_csrf(client, app):
    task = create_task(client)
    app.config["CSRF_ENABLED"] = True
    assert client.post("/routine/1", data=profile_data()).status_code == 400
    assert client.post(review_url(task), data={"status": "performed"}).status_code == 400


def test_account_deletion_removes_profile_and_daily_reviews(client):
    client.post("/routine/1", data=profile_data())
    task = create_task(client)
    client.post(review_url(task), data={"status": "performed", "revision": "0"})
    client.post("/auth/account/delete", data={
        "confirm": "delete", "current_password": TEST_PASSWORD,
    })
    for model in (Routine, DailyReview):
        assert db.session.scalar(select(func.count()).select_from(model)) == 0


def test_reminder_is_in_app_and_clears_after_review(client, monkeypatch):
    client.post("/routine/1", data=profile_data(review_time="00:00"))
    day = date(2026, 11, 25)
    monkeypatch.setattr(RoutineService, "local_now", staticmethod(
        lambda routine=None, now=None: datetime(2026, 11, 25, 21, tzinfo=timezone.utc)
    ))
    task = create_task(client, day=day)
    assert "Es hora de revisar tu día" in client.get("/today").get_data(as_text=True)
    client.post(review_url(task), data={"status": "performed", "revision": "0"})
    assert "Es hora de revisar tu día" not in client.get("/today").get_data(as_text=True)


def test_old_review_correction_does_not_override_a_later_completion(client):
    client.get("/today")
    today = RoutineService.local_now().date()
    yesterday = today - timedelta(days=1)
    task = create_task(client, day=yesterday)
    client.post(review_url(task), data={
        "status": "skipped", "reason": "commute", "revision": "0",
    })
    client.post(review_url(task, today), data={"status": "performed", "revision": "0"})
    assert task.status == "completed"
    client.post(review_url(task), data={
        "status": "skipped", "reason": "rest_health", "revision": "1",
    })
    assert task.status == "completed"


def test_review_and_completion_roll_back_together_on_commit_failure(client, monkeypatch):
    from sqlalchemy.exc import IntegrityError

    task = create_task(client)

    def fail_commit():
        raise IntegrityError("test commit failure", {}, Exception("test fixture"))

    monkeypatch.setattr(db.session, "commit", fail_commit)
    with pytest.raises(ValidationError):
        DailyService.record(task.due_date, "task", task.id, {
            "status": "performed", "revision": "0",
        })
    assert task.status == "pending"
    assert db.session.scalar(select(func.count(DailyReview.id))) == 0
