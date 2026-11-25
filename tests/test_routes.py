import pytest

from app.extensions import db
from app.models import Task


@pytest.mark.parametrize("path", ["/", "/tasks/", "/habits/", "/goals/", "/calendar", "/analysis/"])
def test_pages_render_and_offer_all_appearances(client, path):
    response = client.get(path)
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'data-theme-select' in page
    for theme in ("light", "dark", "black"):
        assert f'value="{theme}"' in page


def test_task_creation_route_persists_task(client, app):
    response = client.post("/tasks/", data={"title": "Ruta probada", "priority": "low"})
    assert response.status_code == 302
    with app.app_context():
        assert db.session.query(Task).filter_by(title="Ruta probada").count() == 1


def test_post_without_csrf_is_rejected_when_enabled(client, app):
    app.config["CSRF_ENABLED"] = True
    response = client.post("/tasks/", data={"title": "No permitido", "priority": "low"})
    assert response.status_code == 400


@pytest.mark.parametrize("query", ["year=1&month=1", "year=2026&month=13", "year=no"])
def test_calendar_invalid_period_falls_back_without_error(client, query):
    assert client.get(f"/calendar?{query}").status_code == 200


def test_calendar_includes_mobile_agenda_and_account_controls(client):
    page = client.get("/calendar").get_data(as_text=True)
    assert 'class="mobile-agenda"' in page
    assert "Agenda del mes" in page
    assert "Mi cuenta" in page
    assert 'action="/auth/logout"' in page


def test_private_responses_are_not_cached(client):
    response = client.get("/tasks/")
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"


def test_analysis_loads_plotly_once_and_skips_empty_figures(client):
    empty = client.get("/analysis/").get_data(as_text=True)
    assert "cdn.plot.ly" not in empty
    client.post("/tasks/", data={"title": "Chart fixture", "priority": "low"})
    with client.application.app_context():
        task = db.session.query(Task).filter_by(title="Chart fixture").one()
        task_id = task.id
    client.post(f"/tasks/{task_id}/toggle")
    page = client.get("/analysis/").get_data(as_text=True)
    assert page.count('src="https://cdn.plot.ly/') == 1
    assert "Plotly.newPlot" in page
