from pathlib import Path

import pytest
from flask_migrate import upgrade

from app import create_app
from app.extensions import db
from app.models import User

TEST_PASSWORD = "correct-password"
MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


@pytest.fixture()
def app(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
            "SECRET_KEY": "test-secret-key-that-is-at-least-32-bytes-long",
            "JWT_SECRET_KEY": "test-jwt-secret-key-that-is-at-least-32-bytes",
        }
    )
    with app.app_context():
        upgrade(directory=str(MIGRATIONS_DIR))
    yield app
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def user_id(app) -> int:
    with app.app_context():
        user = User(username="tester")
        user.set_password(TEST_PASSWORD)
        db.session.add(user)
        db.session.commit()
        return user.id
