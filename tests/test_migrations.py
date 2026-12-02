"""Synthetic legacy fixtures live only in pytest's temporary directory."""
import sqlite3

import pytest
from sqlalchemy import select, text

from app import create_app
from app.extensions import db
from app.models import Goal, Habit, Task, User


def legacy_database(path):
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            CREATE TABLE tasks (
                id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT,
                priority TEXT NOT NULL, status TEXT NOT NULL, due_date DATE,
                completed_at DATETIME, created_at DATETIME NOT NULL
            );
            CREATE TABLE habits (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, frequency TEXT NOT NULL,
                weekdays TEXT NOT NULL, start_date DATE NOT NULL,
                active BOOLEAN NOT NULL, created_at DATETIME NOT NULL
            );
            CREATE TABLE goals (
                id INTEGER PRIMARY KEY, title TEXT NOT NULL, unit TEXT NOT NULL,
                initial_value FLOAT NOT NULL, target_value FLOAT NOT NULL,
                current_value FLOAT NOT NULL, start_date DATE NOT NULL,
                target_date DATE, status TEXT NOT NULL, created_at DATETIME NOT NULL
            );
            CREATE TABLE task_events (
                id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id),
                event_type TEXT NOT NULL, occurred_at DATETIME NOT NULL
            );
            CREATE TABLE habit_checkins (
                id INTEGER PRIMARY KEY, habit_id INTEGER NOT NULL REFERENCES habits(id),
                checkin_date DATE NOT NULL, completed BOOLEAN NOT NULL,
                created_at DATETIME NOT NULL, UNIQUE (habit_id, checkin_date)
            );
            CREATE TABLE goal_updates (
                id INTEGER PRIMARY KEY, goal_id INTEGER NOT NULL REFERENCES goals(id),
                value FLOAT NOT NULL, recorded_at DATE NOT NULL
            );
            INSERT INTO tasks VALUES (
                1, 'Legacy task', NULL, 'low', 'completed', '2026-01-01',
                '2026-01-01 12:00:00', '2026-01-01 10:00:00'
            );
            INSERT INTO habits VALUES (
                1, 'Legacy habit', 'daily', '', '2026-01-01', 1, '2026-01-01 10:00:00'
            );
            INSERT INTO goals VALUES (
                1, 'Legacy goal', 'pages', 0, 10, 5, '2026-01-01', NULL,
                'active', '2026-01-01 10:00:00'
            );
            INSERT INTO task_events VALUES (1, 1, 'completed', '2026-01-01 12:00:00');
            INSERT INTO habit_checkins VALUES (
                1, 1, '2026-01-01', 1, '2026-01-01 12:00:00'
            );
            INSERT INTO goal_updates VALUES (1, 1, 5, '2026-01-01');
        """)


def config(path):
    return {
        "DATABASE_URL": f"sqlite:///{path.as_posix()}",
        "SECRET_KEY": "test-key", "TESTING": True, "CSRF_ENABLED": False,
    }


def test_upgrade_preserves_records_backup_and_explicit_claim(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    legacy_database(path)
    app = create_app(config(path))
    backups = list(tmp_path.glob("*.backup-*"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(tasks)")}
        assert "user_id" not in columns
        assert connection.execute("SELECT title FROM tasks").fetchone()[0] == "Legacy task"
    client = app.test_client()
    client.post("/auth/register", data={
        "username": "new_owner", "password": "test-only-password-123",
        "confirm_password": "test-only-password-123",
    })
    assert "Legacy" not in client.get("/tasks/").get_data(as_text=True)
    with app.app_context():
        for model in (Task, Habit, Goal):
            assert db.session.get(model, 1).user_id is None
        assert len(db.session.get(Task, 1).events) == 1
        assert len(db.session.get(Habit, 1).checkins) == 1
        assert len(db.session.get(Goal, 1).updates) == 1
    runner = app.test_cli_runner()
    assert runner.invoke(args=["assign-legacy", "--username", "new_owner"]).exit_code != 0
    result = runner.invoke(args=["assign-legacy", "--username", "new_owner", "--confirm"])
    assert result.exit_code == 0, result.output
    assert "Legacy task" in client.get("/tasks/").get_data(as_text=True)
    with app.app_context():
        owner = db.session.scalar(select(User))
        assert all(db.session.get(m, 1).user_id == owner.id for m in (Task, Habit, Goal))
        assert db.session.execute(text("PRAGMA foreign_key_check")).all() == []
        db.session.remove()
        db.engine.dispose()
    # A second startup does not migrate or back up again.
    restarted = create_app(config(path))
    assert len(list(tmp_path.glob("*.backup-*"))) == 1
    with restarted.app_context():
        assert db.session.get(Task, 1).title == "Legacy task"
        db.session.remove()
        db.engine.dispose()


def test_migration_failure_rolls_back_ddl_and_preserves_backup(tmp_path, monkeypatch):
    path = tmp_path / "legacy.sqlite3"
    legacy_database(path)
    original = db.create_all

    def fail_after_create(bind=None):
        original(bind)
        raise RuntimeError("Test migration failure")

    monkeypatch.setattr(db, "create_all", fail_after_create)
    with pytest.raises(RuntimeError, match="Test migration failure"):
        create_app(config(path))
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT title FROM tasks").fetchone()[0] == "Legacy task"
        assert "user_id" not in {
            row[1] for row in connection.execute("PRAGMA table_info(tasks)")
        }
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE name='users'"
        ).fetchone() is None
    assert len(list(tmp_path.glob("*.backup-*"))) == 1


def test_application_instances_do_not_share_engines(tmp_path):
    first = create_app(config(tmp_path / "first.sqlite3"))
    second = create_app(config(tmp_path / "second.sqlite3"))
    with first.app_context():
        first_engine = db.engine
        db.session.add(User(username="first", password_hash="test-fixture"))
        db.session.commit()
    with second.app_context():
        assert db.engine is not first_engine
        assert db.session.scalar(select(User)) is None
        db.engine.dispose()
    with first.app_context():
        assert db.session.scalar(select(User)).username == "first"
        db.session.remove()
        db.engine.dispose()


def test_production_rejects_missing_secret(tmp_path):
    values = {**config(tmp_path / "production.sqlite3"),
              "ENVIRONMENT": "production", "SECRET_KEY": None}
    with pytest.raises(RuntimeError, match="LIFETRACK_SECRET_KEY"):
        create_app(values)


def test_local_secret_persists_between_app_instances(tmp_path):
    from flask import Flask
    from app.config import Config, configure_secret

    for _ in range(2):
        app = Flask(__name__, instance_path=str(tmp_path / "instance"))
        app.config.from_object(Config)
        app.config.update(SECRET_KEY=None, ENVIRONMENT="development")
        configure_secret(app)
        path = tmp_path / "instance" / "secret.key"
        assert app.config["SECRET_KEY"] == path.read_text(encoding="utf-8")
        if _ == 0:
            original = app.config["SECRET_KEY"]
        else:
            assert app.config["SECRET_KEY"] == original


def test_daily_tables_upgrade_preserves_existing_accounts_and_tasks(tmp_path):
    from app.models import DailyReview, Routine

    path = tmp_path / "before_d2.sqlite3"
    initial = create_app(config(path))
    with initial.app_context():
        user = User(username="existing", password_hash="test-fixture")
        db.session.add(user)
        db.session.flush()
        db.session.add(Task(title="Existing task", user_id=user.id))
        db.session.commit()
        DailyReview.__table__.drop(db.engine)
        Routine.__table__.drop(db.engine)
        db.session.remove()
        db.engine.dispose()
    upgraded = create_app(config(path))
    assert len(list(tmp_path.glob("*.backup-*"))) == 1
    with upgraded.app_context():
        assert db.session.scalar(select(User)).username == "existing"
        assert db.session.scalar(select(Task)).title == "Existing task"
        assert db.session.scalar(select(Routine)) is None
        assert db.session.execute(text("PRAGMA foreign_key_check")).all() == []
        db.session.remove()
        db.engine.dispose()


def test_upgrade_requires_confirmation_of_old_routine_preference(tmp_path):
    from app.models import Routine

    path = tmp_path / "previous.sqlite3"
    previous = create_app(config(path))
    with previous.app_context():
        db.session.remove()
        db.engine.dispose()
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            ALTER TABLE routines DROP COLUMN availability_confirmed;
            ALTER TABLE tasks DROP COLUMN estimated_minutes;
            ALTER TABLE habits DROP COLUMN estimated_minutes;
            INSERT INTO users(id,username,password_hash,session_version,created_at)
            VALUES(7,'existing','fixture',1,'2026-01-01');
            INSERT INTO routines(user_id,timezone_name,review_time,day_end,available_start,
                                 available_end,weekdays,usual_activities,personal_goal,updated_at)
            VALUES(7,'UTC','20:00','21:00','09:00','10:00','0','','','2026-01-01');
        """)
    upgraded = create_app(config(path))
    with upgraded.app_context():
        routine = db.session.get(Routine, 7)
        assert routine.available_start.hour == 9 and not routine.availability_confirmed
        assert db.session.execute(text("PRAGMA foreign_key_check")).all() == []
        db.session.remove()
        db.engine.dispose()
    assert len(list(tmp_path.glob("*.backup-*"))) == 1
