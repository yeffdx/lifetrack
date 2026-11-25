from datetime import date

import pytest
from flask import g
from sqlalchemy import select
from werkzeug.exceptions import NotFound

from app.extensions import db
from app.models import Goal, Habit, Task
from app.services import TaskService
from conftest import TEST_PASSWORD


def second_account(app):
    client = app.test_client()
    response = client.post("/auth/register", data={
        "username": "other_user", "password": TEST_PASSWORD,
        "confirm_password": TEST_PASSWORD,
    })
    assert response.status_code == 302
    return client


def test_other_account_cannot_read_or_mutate_any_record(client, app):
    today = date.today().isoformat()
    client.post("/tasks/", data={"title": "Private task", "due_date": today})
    client.post("/habits/", data={"name": "Private habit", "frequency": "daily"})
    client.post("/goals/", data={
        "title": "Private goal", "unit": "Private unit", "initial_value": "0",
        "target_value": "10", "target_date": today,
    })
    task, habit, goal = (db.session.scalar(select(m)) for m in (Task, Habit, Goal))
    other = second_account(app)
    for path in ("/", "/tasks/", "/habits/", "/goals/", "/calendar", "/analysis/"):
        page = other.get(path)
        assert page.status_code == 200
        assert "Private" not in page.get_data(as_text=True)
    for path in (f"/tasks/{task.id}/edit", f"/habits/{habit.id}/edit"):
        assert other.get(path).status_code == 404
    for path in (
        f"/tasks/{task.id}/edit", f"/tasks/{task.id}/toggle", f"/tasks/{task.id}/delete",
        f"/habits/{habit.id}/edit", f"/habits/{habit.id}/checkin",
        f"/habits/{habit.id}/delete", f"/goals/{goal.id}/progress",
        f"/goals/{goal.id}/delete",
    ):
        assert other.post(path).status_code == 404
    assert task.status == "pending"
    assert len(habit.checkins) == 0
    assert goal.current_value == 0
    with app.test_request_context():
        # Service-level checks also reject a record obtained outside a route.
        with pytest.raises(NotFound):
            TaskService.toggle_completion(task)


def test_create_ignores_forged_owner_and_redirects_stay_local(client, app):
    response = client.post("/tasks/", data={
        "title": "Owned task", "user_id": "9999",
    }, headers={"Referer": "https://external.invalid/"})
    assert response.location == "/tasks/"
    task = db.session.scalar(select(Task))
    assert task.user_id == g.user.id
    response = client.post(f"/tasks/{task.id}/toggle", headers={
        "Referer": "https://external.invalid/",
    })
    assert response.location == "/tasks/"
