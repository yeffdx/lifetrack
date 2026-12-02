"""Fábrica local con una base independiente y actividades de ejemplo persistentes."""
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, flash, g, redirect, request, url_for
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from app import create_app
from app.clock import account_zone, local_now
from app.config import Config
from app.csrf import require_csrf
from app.extensions import db
from app.models import (
    DailyReview, DemoClock, FocusPreference, Goal, GoalUpdate, Habit, HabitCheckin,
    Routine, Task, TaskEvent, User,
)
from app.models.daily import ScheduleBlock

USERNAME = "demo"
PASSWORD = "LifeTrack-demo-2026!"
START_DAY = date(2026, 11, 23)
ZONE_NAME = "America/Lima"
demo_bp = Blueprint("demo", __name__, url_prefix="/demo")


def seed_demo():
    existing = db.session.scalar(select(User).where(User.username == USERNAME))
    if existing is not None:
        if db.session.get(DemoClock, existing.id) is None:
            raise RuntimeError("El usuario demo ya pertenece a otra cuenta.")
        return

    user = User(username=USERNAME, password_hash=generate_password_hash(PASSWORD))
    db.session.add(user)
    try:
        db.session.flush()
        add_examples(user.id)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        # Dos arranques simultáneos pueden intentar crear la misma cuenta de ejemplo.
        other = db.session.scalar(select(User).where(User.username == USERNAME))
        if other is None or db.session.get(DemoClock, other.id) is None:
            raise


def add_examples(owner):
    first = START_DAY - timedelta(days=7)
    start_utc = datetime.combine(START_DAY, time(9), ZoneInfo(ZONE_NAME)).astimezone(timezone.utc)
    routine = Routine(
        user_id=owner, timezone_name=ZONE_NAME, review_time=time(20), day_end=time(21),
        available_start=time(9), available_end=time(12), weekdays="0,1,2,3,4",
        availability_confirmed=True,
    )
    habit = Habit(user_id=owner, name="Leer un capítulo", start_date=first, estimated_minutes=20)
    goal = Goal(
        user_id=owner, title="Terminar un libro", unit="capítulos", initial_value=0,
        target_value=12, current_value=6, start_date=first,
        target_date=START_DAY + timedelta(days=7),
    )
    pending = Task(
        user_id=owner, title="Preparar el resumen de lectura", priority="high",
        estimated_minutes=25, due_date=START_DAY,
    )
    finished_at = datetime.combine(first, time(15))
    finished = Task(
        user_id=owner, title="Elegir un libro", due_date=first, status="completed",
        created_at=finished_at - timedelta(hours=1), completed_at=finished_at,
    )
    habit.created_at = finished_at - timedelta(hours=1)
    db.session.add_all([
        routine, habit, goal, pending, finished,
        DemoClock(user_id=owner, instant_utc=start_utc.replace(tzinfo=None)),
        FocusPreference(user_id=owner, focus="habit", rest_minutes=5),
        ScheduleBlock(user_id=owner, day=START_DAY, start_time=time(10), end_time=time(10, 30), kind="busy"),
        ScheduleBlock(user_id=owner, day=START_DAY, start_time=time(11), end_time=time(11, 15), kind="rest"),
        TaskEvent(task=finished, event_type="completed", occurred_at=finished_at),
        GoalUpdate(goal=goal, recorded_at=first, value=0),
        GoalUpdate(goal=goal, recorded_at=START_DAY - timedelta(days=1), value=6),
    ])
    db.session.flush()
    for offset, minutes in enumerate((20, 21, 18, 19, 22, 40)):
        day = first + timedelta(days=offset + 1)
        db.session.add_all([
            HabitCheckin(habit=habit, checkin_date=day, completed=True),
            DailyReview(
                user_id=owner, kind="habit", source_id=habit.id, source_created_at=habit.created_at,
                day=day, original_date=day, revision=1, title=habit.name, timezone_name=ZONE_NAME,
                status="performed", planned_minutes=20, actual_minutes=minutes,
                created_at=datetime.combine(day, time(22)),
            ),
        ])


@demo_bp.post("/clock")
@require_csrf
def set_clock():
    if g.demo_clock is None:
        abort(403)
    if request.form.get("action") == "reset":
        g.demo_clock.instant_utc = None
    else:
        try:
            wall = datetime.strptime(request.form.get("local_time", ""), "%Y-%m-%dT%H:%M")
            if not 1900 <= wall.year <= 2100:
                raise ValueError
        except ValueError:
            abort(400, "Elige una fecha entre 1900 y 2100 y una hora válida.")
        zone = account_zone()
        # Una hora omitida o repetida por el cambio estacional no identifica un instante único.
        instants = {wall.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc) for fold in (0, 1)}
        valid = [instant for instant in instants if instant.astimezone(zone).replace(tzinfo=None) == wall]
        if len(valid) != 1:
            abort(400, "Esta hora cambia con el horario estacional. Elige otra hora.")
        g.demo_clock.instant_utc = valid[0].replace(tzinfo=None)
    db.session.commit()
    flash("Reloj de prueba actualizado.", "success")
    return redirect(url_for("daily.today"))


def create_demo_app(instance_path=None):
    if Config.ENVIRONMENT == "production":
        raise RuntimeError("La demostración está disponible únicamente en desarrollo.")
    directory = Path(instance_path or Path(__file__).resolve().parents[1] / "instance" / "demo").resolve()
    database = directory / "lifetrack-demo.sqlite3"
    normal = make_url(Config.DATABASE_URL)
    if normal.get_backend_name() == "sqlite" and normal.database and Path(normal.database).resolve() == database:
        raise RuntimeError("La base de demostración debe estar separada de la base habitual.")
    app = create_app({
        "DATABASE_URL": f"sqlite:///{database.as_posix()}", "SECRET_KEY": None,
        "SESSION_COOKIE_NAME": "lifetrack_demo", "DEBUG": False,
    }, instance_path=str(directory))
    app.register_blueprint(demo_bp)

    @app.before_request
    def load_clock():
        g.demo_clock = None
        if g.user and g.user.username == USERNAME:
            g.demo_clock = db.session.get(DemoClock, g.user.id)
        if (g.demo_clock and request.method == "POST"
                and request.endpoint in {"auth.account", "auth.delete_account"}):
            abort(403, "Los datos de acceso de la cuenta de prueba son fijos.")

    @app.context_processor
    def display_clock():
        clock = getattr(g, "demo_clock", None)
        return {"demo_clock": clock, "demo_now": local_now() if clock else None}

    with app.app_context():
        seed_demo()
    return app
