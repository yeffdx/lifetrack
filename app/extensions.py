from flask import current_app
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker


class Base(DeclarativeBase):
    pass


class Database:
    """Small SQLAlchemy integration, kept independent of Flask extensions."""

    @property
    def engine(self):
        return current_app.extensions["lifetrack_db"]["engine"]

    @property
    def session(self):
        return current_app.extensions["lifetrack_db"]["session"]

    def init_app(self, app):
        engine = create_engine(
            app.config["DATABASE_URL"],
            echo=app.config["SQL_ECHO"],
            connect_args=(
                {"check_same_thread": False}
                if app.config["DATABASE_URL"].startswith("sqlite") else {}
            ),
        )
        if app.config["DATABASE_URL"].startswith("sqlite"):
            event.listen(engine, "connect", self._enable_sqlite_foreign_keys)
        sessions = scoped_session(sessionmaker(bind=engine, expire_on_commit=False))
        app.extensions["lifetrack_db"] = {"engine": engine, "session": sessions}
        app.teardown_appcontext(lambda _exception: sessions.remove())

    @staticmethod
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def create_all(self, bind=None):
        Base.metadata.create_all(bind if bind is not None else self.engine)


db = Database()
