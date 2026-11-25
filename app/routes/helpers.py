from functools import wraps

from flask import flash, redirect, url_for

from app.extensions import db
from app.services.validation import ValidationError


def handle_validation(endpoint: str):
    """Convert expected domain errors into user feedback, not HTTP 500 errors."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            try:
                return view(*args, **kwargs)
            except ValidationError as exc:
                db.session.rollback()
                flash(str(exc), "error")
                return redirect(url_for(endpoint))
        return wrapped
    return decorator
