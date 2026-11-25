import pytest
from flask import g
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import Base, db
from app.models import User

TEST_PASSWORD = "test-only-password-123"
TEST_HASH = generate_password_hash(TEST_PASSWORD)


@pytest.fixture()
def app(tmp_path):
    database = (tmp_path / "test.sqlite3").as_posix()
    application = create_app({
        "TESTING": True,
        "CSRF_ENABLED": False,
        "SECRET_KEY": "test-secret",
        "DATABASE_URL": f"sqlite:///{database}",
    })
    with application.app_context():
        user = User(username="test_user", password_hash=TEST_HASH)
        db.session.add(user)
        db.session.commit()
        g.user = user
        yield application
        db.session.remove()
        Base.metadata.drop_all(db.engine)
        db.engine.dispose()


@pytest.fixture()
def client(app):
    client = app.test_client()
    response = client.post("/auth/login", data={
        "username": "test_user", "password": TEST_PASSWORD,
    })
    assert response.status_code == 302
    return client
