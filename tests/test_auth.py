import re

import pytest
from sqlalchemy import func, select
from werkzeug.security import check_password_hash

from app.extensions import db
from app.models import FocusPreference, Goal, Habit, Task, User
from conftest import TEST_PASSWORD


def csrf(client, path):
    page = client.get(path).get_data(as_text=True)
    return re.search(r'name="_csrf_token" value="([^"]+)"', page).group(1)


@pytest.mark.parametrize("path", [
    "/", "/tasks/", "/habits/", "/goals/", "/calendar", "/analysis/",
    "/auth/account",
])
def test_anonymous_cannot_access_private_pages(app, path):
    response = app.test_client().get(path)
    assert response.status_code == 302
    assert response.location == "/auth/login"


def test_registration_login_logout_and_password_hash(app):
    client = app.test_client()
    app.config["CSRF_ENABLED"] = True
    data = {
        "username": "New_User", "password": TEST_PASSWORD,
        "confirm_password": TEST_PASSWORD,
    }
    assert client.post("/auth/register", data=data).status_code == 400
    data["_csrf_token"] = csrf(client, "/auth/register")
    assert client.post("/auth/register", data=data).status_code == 302
    user = db.session.scalar(select(User).where(User.username == "new_user"))
    assert user.focus_preference is None
    assert user.password_hash != TEST_PASSWORD
    assert user.password_hash.startswith("scrypt:")
    assert check_password_hash(user.password_hash, TEST_PASSWORD)
    assert client.get("/auth/logout").status_code == 405
    assert client.post("/auth/logout").status_code == 400
    token = csrf(client, "/auth/account")
    assert client.post("/auth/logout", data={"_csrf_token": token}).status_code == 302
    assert client.get("/tasks/").status_code == 302
    login_data = {"username": "new_user", "password": TEST_PASSWORD}
    assert client.post("/auth/login", data=login_data).status_code == 400
    login_data["_csrf_token"] = csrf(client, "/auth/login")
    assert client.post("/auth/login", data=login_data).status_code == 302


def test_duplicate_username_and_short_password(app):
    client = app.test_client()
    for data in [
        {"username": "test_user", "password": TEST_PASSWORD,
         "confirm_password": TEST_PASSWORD},
        {"username": "new_user", "password": "short", "confirm_password": "short"},
    ]:
        assert client.post("/auth/register", data=data).status_code == 400
    assert db.session.scalar(select(func.count(User.id))) == 1


def test_focus_at_registration_edits_and_clears_for_current_user_only(app, client):
    original = db.session.scalar(select(User).where(User.username == "test_user"))
    assert client.post("/auth/account/preferences", data={
        "focus": "task",
    }).status_code == 302
    other = app.test_client()
    response = other.post("/auth/register", data={
        "username": "second_user", "password": TEST_PASSWORD,
        "confirm_password": TEST_PASSWORD, "focus": "habit", "rest_minutes": "15",
    })
    assert response.status_code == 302
    account = db.session.scalar(select(User).where(User.username == "second_user"))
    pref = db.session.get(FocusPreference, account.id)
    assert (pref.focus, pref.rest_minutes) == ("habit", 15)
    page = other.get("/auth/account").get_data(as_text=True)
    assert 'value="habit" checked' in page
    assert 'value="15" selected' in page
    response = other.post("/auth/account/preferences", data={
        "user_id": str(original.id), "focus": "", "rest_minutes": "10",
    })
    assert response.location.endswith("#enfoque")
    assert (pref.focus, pref.rest_minutes) == (None, 10)
    assert other.post("/auth/account/preferences", data={
        "focus": "", "rest_minutes": "",
    }).status_code == 302
    assert db.session.get(FocusPreference, account.id) is None
    assert db.session.get(FocusPreference, original.id).focus == "task"


@pytest.mark.parametrize("selection", [
    {"focus": "inventado", "rest_minutes": "5"},
    {"focus": "habit", "rest_minutes": "999"},
])
def test_invalid_focus_is_atomic_at_registration_and_when_editing(app, client, selection):
    credentials = {"username": "second_user", "password": TEST_PASSWORD,
                   "confirm_password": TEST_PASSWORD}
    guest = app.test_client()
    response = guest.post("/auth/register", data={**credentials, **selection})
    assert response.status_code == 400
    assert 'value="second_user"' in response.get_data(as_text=True)
    assert db.session.scalar(select(User).where(User.username == "second_user")) is None
    client.post("/auth/account/preferences", data={"focus": "task", "rest_minutes": "10"})
    assert client.post("/auth/account/preferences", data=selection).status_code == 400
    pref = db.session.scalar(select(FocusPreference))
    assert (pref.focus, pref.rest_minutes) == ("task", 10)


def test_preference_edits_require_login_and_csrf(app, client):
    app.config["CSRF_ENABLED"] = True
    data = {"focus": "habit", "rest_minutes": "5"}
    assert app.test_client().post("/auth/account/preferences", data=data).location == "/auth/login"
    assert client.post("/auth/account/preferences", data=data).status_code == 400
    assert db.session.scalar(select(FocusPreference)) is None
    data["_csrf_token"] = csrf(client, "/auth/account")
    assert client.post("/auth/account/preferences", data=data).status_code == 302


def test_malformed_csrf_is_a_client_error_not_a_server_error(app):
    app.config["CSRF_ENABLED"] = True
    response = app.test_client().post("/auth/login", data={"_csrf_token": "inválido"})
    assert response.status_code == 400


def test_authentication_failures_are_limited(app):
    client = app.test_client()
    for _ in range(10):
        response = client.post("/auth/login", data={
            "username": "unknown", "password": "wrong-password",
        })
        assert "incorrectos" in response.get_data(as_text=True)
    response = client.post("/auth/login", data={
        "username": "test_user", "password": TEST_PASSWORD,
    })
    assert "Demasiados intentos" in response.get_data(as_text=True)


def test_password_change_invalidates_other_sessions(client, app):
    other = app.test_client()
    other.post("/auth/login", data={"username": "test_user", "password": TEST_PASSWORD})
    response = client.post("/auth/account", data={
        "current_password": TEST_PASSWORD, "password": "a-new-password-123",
        "confirm_password": "a-new-password-123",
    })
    assert response.location == "/auth/login"
    assert other.get("/tasks/").location == "/auth/login"
    assert other.post("/auth/login", data={
        "username": "test_user", "password": TEST_PASSWORD,
    }).status_code == 400


def test_account_forms_and_failed_password_change_preserve_access(client):
    response = client.get("/auth/account")
    assert response.status_code == 200
    assert 'autocomplete="current-password"' in response.get_data(as_text=True)
    assert client.post("/auth/account", data={
        "current_password": "incorrect", "password": "a-new-password-123",
        "confirm_password": "a-new-password-123",
    }).status_code == 400
    assert client.get("/tasks/").status_code == 200


def test_account_deletion_removes_owned_history_only(client, app):
    client.post("/auth/account/preferences", data={"focus": "habit"})
    client.post("/tasks/", data={"title": "Owned task", "priority": "low"})
    task = db.session.scalar(select(Task))
    client.post(f"/tasks/{task.id}/toggle")
    client.post("/habits/", data={"name": "Owned habit", "frequency": "daily"})
    habit = db.session.scalar(select(Habit))
    client.post(f"/habits/{habit.id}/checkin")
    client.post("/goals/", data={
        "title": "Owned goal", "unit": "pages", "initial_value": "0", "target_value": "10",
    })
    assert client.post("/auth/account/delete", data={
        "confirm": "delete", "current_password": "incorrect",
    }).status_code == 400
    response = client.post("/auth/account/delete", data={
        "confirm": "delete", "current_password": TEST_PASSWORD,
    })
    assert response.status_code == 302
    for model in (Task, Habit, Goal, User, FocusPreference):
        assert db.session.scalar(select(func.count()).select_from(model)) == 0
