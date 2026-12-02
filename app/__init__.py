"""LifeTrack application factory."""
from flask import Flask, render_template
from werkzeug.exceptions import HTTPException

from .config import Config, configure_secret
from .csrf import init_csrf
from .extensions import db


def create_app(config_override: dict | None = None, *, instance_path=None) -> Flask:
    app = Flask(__name__, instance_path=instance_path)
    app.config.from_object(Config)
    if config_override:
        app.config.update(config_override)

    configure_secret(app)
    db.init_app(app)
    init_csrf(app)

    from .routes.main import main_bp
    from .routes.tasks import tasks_bp
    from .routes.habits import habits_bp
    from .routes.goals import goals_bp
    from .routes.analysis import analysis_bp
    from .routes.auth import auth_bp
    from .routes.daily import daily_bp
    from .migrations import init_migrations, upgrade_schema
    from .security import init_security

    app.register_blueprint(main_bp)
    app.register_blueprint(tasks_bp, url_prefix="/tasks")
    app.register_blueprint(habits_bp, url_prefix="/habits")
    app.register_blueprint(goals_bp, url_prefix="/goals")
    app.register_blueprint(analysis_bp, url_prefix="/analysis")
    app.register_blueprint(auth_bp)
    app.register_blueprint(daily_bp)
    init_security(app)
    init_migrations(app)

    @app.errorhandler(HTTPException)
    def http_error(error):
        return render_template("error.html", error=error), error.code

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        return render_template("error.html", error=error), 500

    with app.app_context():
        upgrade_schema()

    return app
