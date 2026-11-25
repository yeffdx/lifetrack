import os
import secrets
from datetime import timedelta
from pathlib import Path


class Config:
    """Configuration read from the environment; secrets are never committed."""

    SECRET_KEY = os.environ.get("LIFETRACK_SECRET_KEY")
    ENVIRONMENT = os.environ.get("LIFETRACK_ENV", "development")
    DATABASE_URL = os.environ.get(
        "LIFETRACK_DATABASE_URL",
        f"sqlite:///{Path(__file__).resolve().parent.parent / 'lifetrack.sqlite3'}",
    )
    SQL_ECHO = False
    DEBUG = os.environ.get("FLASK_DEBUG") == "1"
    CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = ENVIRONMENT == "production"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
    MAX_CONTENT_LENGTH = 64 * 1024


def configure_secret(app):
    if app.config["ENVIRONMENT"] == "production":
        if not app.config["SECRET_KEY"] or len(app.config["SECRET_KEY"]) < 32:
            raise RuntimeError("Producción requiere LIFETRACK_SECRET_KEY de 32 caracteres o más.")
        if app.config["DEBUG"] or not app.config["CSRF_ENABLED"]:
            raise RuntimeError("Producción requiere DEBUG desactivado y CSRF activado.")
        app.config["SESSION_COOKIE_SECURE"] = True
    if app.config["SECRET_KEY"]:
        return
    secret_path = Path(app.instance_path) / "secret.key"
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with secret_path.open("x", encoding="utf-8") as secret_file:
            secret_file.write(secrets.token_hex(32))
        secret_path.chmod(0o600)
    except FileExistsError:
        pass
    app.config["SECRET_KEY"] = secret_path.read_text(encoding="utf-8").strip()
    if len(app.config["SECRET_KEY"]) < 32:
        raise RuntimeError("La clave local de sesión no es válida.")
