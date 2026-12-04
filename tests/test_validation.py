from datetime import timedelta

import pytest

from app.clock import local_today
from app.services import HabitService
from app.services.validation import ValidationError, required_text


def test_required_text_message_fits_any_field():
    with pytest.raises(ValidationError, match="Completa la unidad."):
        required_text("   ", "La unidad", 40)
    with pytest.raises(ValidationError, match="Completa el título."):
        required_text("", "El título", 160)


def test_habit_rejects_start_date_too_far_in_the_past(app):
    with app.test_request_context():
        old = (local_today() - timedelta(days=4000)).isoformat()
        with pytest.raises(ValidationError):
            HabitService.create({"name": "Leer", "frequency": "daily", "start_date": old})
        recent = (local_today() - timedelta(days=30)).isoformat()
        habit = HabitService.create({"name": "Leer", "frequency": "daily", "start_date": recent})
        with pytest.raises(ValidationError):
            HabitService.update(habit, {"name": "Leer", "frequency": "daily", "start_date": old})
