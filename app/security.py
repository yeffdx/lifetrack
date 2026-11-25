"""Session loading, route protection and a single ownership boundary."""
from flask import abort, g, redirect, request, session, url_for
from sqlalchemy import select

from .extensions import db
from .models import User


def current_user_id() -> int:
    if getattr(g, "user", None) is None:
        abort(401)
    return g.user.id


def owned_query(model):
    return select(model).where(model.user_id == current_user_id())


def owned_or_404(model, record_id):
    record = db.session.scalar(owned_query(model).where(model.id == record_id))
    if record is None:
        abort(404)
    return record


def assert_owner(record):
    if record.user_id != current_user_id():
        abort(404)


def init_security(app):
    @app.before_request
    def load_account():
        g.user = None
        user_id = session.get("user_id")
        if isinstance(user_id, int):
            user = db.session.get(User, user_id)
            if user and session.get("session_version") == user.session_version:
                g.user = user
            else:
                session.clear()
        public = {
            "auth.login", "auth.login_submit", "auth.register",
            "auth.register_submit", "static",
        }
        if request.endpoint and request.endpoint not in public and g.user is None:
            return redirect(url_for("auth.login"))

    @app.after_request
    def protect_response(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response
