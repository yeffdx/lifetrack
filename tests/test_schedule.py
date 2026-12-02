from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.extensions import db
from app.models import Habit, Task
from app.models.daily import ScheduleBlock
from app.services.routine import RoutineService
from conftest import TEST_PASSWORD


@pytest.fixture
def clock(monkeypatch):
    now = datetime(2026, 11, 23, 9, 0, 20, tzinfo=timezone.utc)
    monkeypatch.setattr(RoutineService, "local_now", staticmethod(lambda routine=None: now))
    return now.date().isoformat()


def test_quick_slot_and_manual_exceptions_reach_today(client, clock):
    form = {"day": clock, "quick_minutes": "30"}
    for _ in range(2):
        assert client.post("/today/blocks", data=form).status_code == 302
    blocks = db.session.scalars(select(ScheduleBlock)).all()
    assert len(blocks) == 1 and blocks[0].start_time.strftime("%H:%M") == "09:01"
    result = client.post("/today/blocks", data={
        "day": clock, "kind": "rest", "start_time": "09:10", "end_time": "09:20",
    }, follow_redirects=True)
    assert result.status_code == 200
    page = result.get_data(as_text=True)
    assert "20 min disponibles" in page and "09:20 – 09:31" in page
    assert client.post(f"/today/blocks/{blocks[0].id}/delete").status_code == 302
    assert "20 min disponibles" not in client.get("/today").get_data(as_text=True)


def test_block_form_validation_ownership_and_csrf(client, app, clock):
    form = {"day": clock, "kind": "busy", "start_time": "13:00", "end_time": "14:00"}
    for invalid in ({"end_time": "12:00"}, {"kind": "unknown"}, {"day": "2026-11-22"},
                    {"quick_minutes": "0"}, {"start_time": "bad"}):
        assert client.post("/today/blocks", data={**form, **invalid}).status_code == 400
    assert db.session.scalar(select(ScheduleBlock)) is None
    client.post("/today/blocks", data=form)
    block = db.session.scalar(select(ScheduleBlock))
    other = app.test_client()
    other.post("/auth/register", data={
        "username": "other_schedule", "password": TEST_PASSWORD, "confirm_password": TEST_PASSWORD,
    })
    assert other.post(f"/today/blocks/{block.id}/delete").status_code == 404
    assert "13:00 – 14:00" not in other.get("/today").get_data(as_text=True)
    app.config["CSRF_ENABLED"] = True
    assert client.post("/today/blocks", data=form).status_code == 400
    assert client.post(f"/today/blocks/{block.id}/delete").status_code == 400


def test_only_confirmed_weekly_preference_is_reused(client, clock):
    client.post("/routine/1", data={"timezone_name": "UTC", "day_end": "20:00", "review_time": "18:00"})
    form = {"weekdays": "0", "available_start": "10:00", "available_end": "11:00"}
    client.post("/routine/2", data=form)
    assert "60 min disponibles" not in client.get("/today").get_data(as_text=True)
    client.post("/routine/2", data={**form, "availability_confirmed": "on"})
    assert "60 min disponibles" in client.get("/today").get_data(as_text=True)
    client.post("/routine/2", data=form)
    assert "60 min disponibles" not in client.get("/today").get_data(as_text=True)


def test_quick_entry_during_repeated_hour_cannot_double_available_minutes(client, monkeypatch):
    first = datetime(2026, 11, 1, 1, 15, tzinfo=ZoneInfo("America/New_York"))
    form = {"day": "2026-11-01", "quick_minutes": "15"}
    monkeypatch.setattr(RoutineService, "local_now", staticmethod(lambda routine=None: first))
    assert client.post("/today/blocks", data=form).status_code == 400
    assert db.session.scalar(select(ScheduleBlock)) is None
    second = first.replace(fold=1)
    monkeypatch.setattr(RoutineService, "local_now", staticmethod(lambda routine=None: second))
    page = client.post("/today/blocks", data=form, follow_redirects=True)
    assert "15 min disponibles" in page.get_data(as_text=True)


@pytest.mark.parametrize(("url", "model", "fields"), [
    ("/tasks/", Task, {"title": "Ensayo"}), ("/habits/", Habit, {"name": "Ensayo", "active": "on"}),
])
def test_activity_duration_survives_legacy_edits_and_can_be_cleared(client, url, model, fields):
    assert client.post(url, data={**fields, "estimated_minutes": "0"}).status_code == 302
    assert db.session.scalar(select(model)) is None
    client.post(url, data={**fields, "estimated_minutes": "17"})
    entity = db.session.scalar(select(model))
    edit = f"{url}{entity.id}/edit"
    assert 'value="17"' in client.get(edit).get_data(as_text=True)
    for data, expected in [(fields, 17), ({**fields, "estimated_minutes": ""}, None)]:
        client.post(edit, data=data)
        db.session.refresh(entity)
        assert entity.estimated_minutes == expected
