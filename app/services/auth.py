"""Account rules using Flask's existing Werkzeug dependency."""
import hashlib
import re
import secrets
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models import FocusPreference, Goal, Habit, LoginAttempt, Task, User
from .validation import ValidationError

DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32))
LOGIN_WINDOW = timedelta(minutes=15)
FOCUS_OPTIONS = {
    "task": "Ponerme al día con mis tareas",
    "habit": "Ser constante con mis hábitos",
}
REST_OPTIONS = (5, 10, 15)


def validate_password(password):
    if not 12 <= len(password) <= 128 or not password.strip():
        raise ValidationError("Usa una contraseña de entre 12 y 128 caracteres.")
    return password


class AuthService:
    @staticmethod
    def _set_focus(user, data):
        focus = data.get("focus") or None
        if focus is not None and focus not in FOCUS_OPTIONS:
            raise ValidationError("Selecciona uno de los enfoques disponibles.")
        rest = data.get("rest_minutes") or None
        if rest is not None and rest not in {str(value) for value in REST_OPTIONS}:
            raise ValidationError("Selecciona una duración de descanso de la lista.")
        if focus is None and rest is None:
            user.focus_preference = None
            return
        preference = user.focus_preference or FocusPreference()
        preference.focus = focus
        preference.rest_minutes = int(rest) if rest is not None else None
        user.focus_preference = preference

    @staticmethod
    def update_focus(user, data):
        AuthService._set_focus(user, data)
        db.session.commit()

    @staticmethod
    def register(data):
        username = data.get("username", "").strip().lower()
        if not re.fullmatch(r"[a-z0-9_]{3,40}", username):
            raise ValidationError(
                "El usuario debe tener entre 3 y 40 letras, números o guiones bajos."
            )
        password = validate_password(data.get("password", ""))
        if password != data.get("confirm_password"):
            raise ValidationError("Las contraseñas no coinciden.")
        user = User(
            username=username, password_hash=generate_password_hash(password)
        )
        AuthService._set_focus(user, data)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError as exc:
            db.session.rollback()
            raise ValidationError("No se puede registrar ese nombre de usuario.") from exc
        return user

    @staticmethod
    def authenticate(username, password, remote_address):
        now = datetime.utcnow()
        # One persistent counter per source address, including unknown accounts.
        key = hashlib.sha256((remote_address or "local").encode()).hexdigest()
        db.session.execute(
            delete(LoginAttempt).where(LoginAttempt.window_start < now - LOGIN_WINDOW)
        )
        attempt = db.session.get(LoginAttempt, key)
        if attempt and attempt.failures >= 10:
            db.session.commit()
            raise ValidationError("Demasiados intentos. Espera 15 minutos.")
        user = db.session.scalar(
            select(User).where(User.username == username.strip().lower())
        )
        valid = check_password_hash(
            user.password_hash if user else DUMMY_HASH, password
        ) if len(password) <= 128 else False
        if not user or not valid:
            if attempt is None:
                attempt = LoginAttempt(key=key, failures=0, window_start=now)
                db.session.add(attempt)
            attempt.failures += 1
            db.session.commit()
            raise ValidationError("Usuario o contraseña incorrectos.")
        if attempt:
            db.session.delete(attempt)
        db.session.commit()
        return user

    @staticmethod
    def change_password(user, data):
        if not check_password_hash(user.password_hash, data.get("current_password", "")):
            raise ValidationError("La contraseña actual no es correcta.")
        password = validate_password(data.get("password", ""))
        if password != data.get("confirm_password"):
            raise ValidationError("Las contraseñas no coinciden.")
        user.password_hash = generate_password_hash(password)
        user.session_version += 1
        db.session.commit()

    @staticmethod
    def delete_account(user, password):
        if not check_password_hash(user.password_hash, password):
            raise ValidationError("La contraseña actual no es correcta.")
        for model in (Task, Habit, Goal):
            records = db.session.scalars(select(model).where(model.user_id == user.id))
            for record in records:
                db.session.delete(record)
        db.session.flush()
        db.session.delete(user)
        db.session.commit()
