from datetime import date, datetime

import pytest
from sqlalchemy import func, select

from app.demo import PASSWORD, START_DAY, USERNAME, create_demo_app
from app.extensions import db
from app.models import DailyReview, DemoClock, Goal, Habit, Task, User


@pytest.fixture
def demo(tmp_path):
    instance = tmp_path / "demo"
    app = create_demo_app(instance)
    app.testing = True
    yield app
    with app.app_context():
        db.engine.dispose()


def post(client, path, **fields):
    with client.session_transaction() as session:
        token = session["csrf_token"]
    return client.post(path, data={"_csrf_token": token, **fields})


def enter_demo(demo):
    client = demo.test_client()
    client.get("/auth/login")
    assert post(client, "/auth/login", username=USERNAME, password=PASSWORD).status_code == 302
    client.get("/today")
    return client


def test_demo_reopens_without_overwriting_changes(demo):
    client = enter_demo(demo)
    assert post(client, "/demo/clock", local_time="2027-05-31T23:55").status_code == 302
    assert post(client, "/tasks/", title="Cambio en la demostración").status_code == 302
    reopened = create_demo_app(demo.instance_path)
    with reopened.app_context():
        assert db.session.scalar(select(func.count(DailyReview.id))) == 6
        assert db.session.scalar(select(Task).where(Task.title == "Cambio en la demostración"))
        assert db.session.scalar(select(DemoClock.instant_utc)) == datetime(2027, 6, 1, 4, 55)
        db.engine.dispose()


def test_demo_clock_matches_calendar_stats_and_persisted_actions(demo):
    client = enter_demo(demo)
    assert b"2026-11-23" in client.get("/today").data
    assert post(client, "/demo/clock", local_time="2027-05-31T23:55").status_code == 302
    assert b'value="2027-05-31"' in client.get("/today").data
    assert b"year=2027" in client.get("/calendar").data
    assert post(client, "/habits/", name="Rutina nocturna", frequency="daily").status_code == 302
    assert post(client, "/goals/", title="Nueva meta", initial_value="0", target_value="5", unit="hojas").status_code == 302
    with demo.app_context():
        task_id = db.session.scalar(select(Task.id).where(Task.status == "pending"))
        habit = db.session.scalar(select(Habit).where(Habit.name == "Rutina nocturna"))
        habit_id = habit.id
        assert habit.start_date == date(2027, 5, 31)
        assert db.session.scalar(select(Goal.start_date).where(Goal.title == "Nueva meta")) == habit.start_date
    post(client, f"/tasks/{task_id}/toggle")
    post(client, f"/habits/{habit_id}/checkin")
    with demo.app_context():
        task = db.session.get(Task, task_id)
        assert task.completed_at == task.events[-1].occurred_at == datetime(2027, 6, 1, 4, 55)
        assert db.session.get(Habit, habit_id).checkins[-1].checkin_date == date(2027, 5, 31)
    assert b"2027-05-31" in client.get("/analysis/").data
    post(client, "/demo/clock", action="reset")
    with demo.app_context():
        assert db.session.scalar(select(DemoClock)).instant_utc is None


def test_only_seeded_account_can_control_clock_or_see_demo_data(demo, app):
    demo_client = enter_demo(demo)
    assert demo_client.post("/demo/clock", data={"local_time": "2025-01-01T00:00"}).status_code == 400
    for path in ("/auth/account", "/auth/account/delete"):
        assert post(demo_client, path, current_password=PASSWORD).status_code == 403

    other = demo.test_client()
    other.get("/auth/register")
    post(other, "/auth/register", username="otra_cuenta", password=PASSWORD, confirm_password=PASSWORD)
    page = other.get("/today")
    assert b"Reloj de prueba" not in page.data and b"Leer un cap" not in page.data
    assert post(other, "/demo/clock", local_time="2025-01-01T00:00").status_code == 403
    assert demo.test_client().post("/demo/clock").location == "/auth/login"

    # La instalación habitual puede tener un homónimo sin ningún privilegio especial.
    regular = app.test_client()
    regular.post("/auth/register", data={"username": USERNAME, "password": PASSWORD, "confirm_password": PASSWORD})
    assert regular.post("/demo/clock").status_code == 404
    assert b"Reloj de prueba" not in regular.get("/today").data
    assert app.config["SESSION_COOKIE_NAME"] != demo.config["SESSION_COOKIE_NAME"]
    assert app.secret_key != demo.secret_key
    with app.app_context():
        assert db.session.scalar(select(func.count(DemoClock.user_id))) == 0
        assert db.session.scalar(select(func.count(Habit.id))) == 0


def test_dst_rejects_nonexistent_and_ambiguous_wall_times(demo):
    client = enter_demo(demo)
    post(client, "/routine/1", timezone_name="America/New_York", review_time="18:00", day_end="20:00")
    for local_time in ("2026-03-08T02:30", "2026-11-01T01:30", "9999-12-01T08:00", ""):
        assert post(client, "/demo/clock", local_time=local_time).status_code == 400
    with demo.app_context():
        assert db.session.scalar(select(DemoClock.instant_utc)).date() == START_DAY
    assert post(client, "/demo/clock", local_time="2026-11-01T02:30").status_code == 302
