"""Additive SQLite transition from the original, single-user schema."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import click
from flask import current_app
from sqlalchemy import inspect, select, text

from .extensions import Base, db

OWNED_TABLES = ("tasks", "habits", "goals")


def upgrade_schema():
    inspector = inspect(db.engine)
    existing = set(inspector.get_table_names())
    columns = {
        table: {column["name"] for column in inspector.get_columns(table)}
        for table in existing.intersection((*OWNED_TABLES, "routines"))
    }
    missing = [t for t in OWNED_TABLES if t in columns and "user_id" not in columns[t]]
    additions = []
    for table in ("tasks", "habits"):
        if table in columns and "estimated_minutes" not in columns[table]:
            additions.append((table, "estimated_minutes INTEGER CHECK (estimated_minutes BETWEEN 1 AND 1440)"))
    if "routines" in columns and "availability_confirmed" not in columns["routines"]:
        additions.append(("routines", "availability_confirmed BOOLEAN NOT NULL DEFAULT 0"))
    if not existing or not (missing or additions or Base.metadata.tables.keys() - existing):
        db.create_all()
        return
    if db.engine.dialect.name != "sqlite":
        raise RuntimeError("La migración del esquema anterior requiere SQLite.")

    database = Path(db.engine.url.database)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup = database.with_name(f"{database.name}.backup-{stamp}")
    # SQLite's backup API includes committed WAL data, unlike a raw file copy.
    with sqlite3.connect(str(database)) as source:
        with sqlite3.connect(str(backup)) as target:
            source.backup(target)
    current_app.logger.info("Copia previa a migración: %s", backup)

    # Explicit BEGIN makes SQLite DDL transactional, including new tables.
    with db.engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        try:
            db.create_all(connection)
            for table, definition in additions:
                connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {definition}")
            for table in missing:
                connection.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN user_id INTEGER "
                    "REFERENCES users(id)"
                )
                connection.exec_driver_sql(
                    f"CREATE INDEX ix_{table}_user_id ON {table} (user_id)"
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise


def init_migrations(app):
    @app.cli.command("assign-legacy")
    @click.option("--username", required=True)
    @click.option("--confirm", is_flag=True, required=True)
    def assign_legacy(username, confirm):
        """Local operator only: explicitly assign all unowned legacy records."""
        from .models import User

        # No HTTP endpoint can claim another person's legacy records.
        user = db.session.scalar(
            select(User).where(User.username == username.strip().lower())
        )
        if user is None:
            raise click.ClickException("La cuenta no existe.")
        counts = {}
        try:
            for table in OWNED_TABLES:
                result = db.session.execute(
                    text(f"UPDATE {table} SET user_id=:owner WHERE user_id IS NULL"),
                    {"owner": user.id},
                )
                counts[table] = result.rowcount
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        click.echo(f"Registros asignados explícitamente: {counts}")
