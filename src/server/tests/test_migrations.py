from pathlib import Path

from flask_migrate import downgrade, upgrade
from sqlalchemy import inspect

from app.extensions import db

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
PREVIOUS_REVISION = "6d52eee75183"
DEEPSEEK_PREVIOUS_REVISION = "a32fee4b77ce"


def test_important_dates_and_colors_migration_round_trip(app):
    with app.app_context():
        downgrade(directory=str(MIGRATIONS_DIR), revision=PREVIOUS_REVISION)

        inspector = inspect(db.engine)
        assert "important_dates" not in inspector.get_table_names()
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        assert "heatmap_low_color" not in user_columns
        assert "heatmap_high_color" not in user_columns
        assert "deepseek_api_key" not in user_columns

        upgrade(directory=str(MIGRATIONS_DIR))

        inspector = inspect(db.engine)
        assert "important_dates" in inspector.get_table_names()
        important_date_columns = {
            column["name"] for column in inspector.get_columns("important_dates")
        }
        assert important_date_columns == {"id", "user_id", "date", "name"}
        indexes = {
            index["name"] for index in inspector.get_indexes("important_dates")
        }
        assert "ix_important_dates_user_id_date" in indexes
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        assert {"heatmap_low_color", "heatmap_high_color"} <= user_columns
        assert "deepseek_api_key" in user_columns


def test_deepseek_api_key_migration_round_trip(app):
    with app.app_context():
        downgrade(
            directory=str(MIGRATIONS_DIR), revision=DEEPSEEK_PREVIOUS_REVISION
        )

        inspector = inspect(db.engine)
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        assert "deepseek_api_key" not in user_columns

        upgrade(directory=str(MIGRATIONS_DIR))

        inspector = inspect(db.engine)
        user_columns = {
            column["name"]: column
            for column in inspector.get_columns("users")
        }
        assert "deepseek_api_key" in user_columns
        assert user_columns["deepseek_api_key"]["nullable"] is True
        assert "VARCHAR(255)" in str(
            user_columns["deepseek_api_key"]["type"]
        ).upper()

        downgrade(
            directory=str(MIGRATIONS_DIR), revision=DEEPSEEK_PREVIOUS_REVISION
        )
        inspector = inspect(db.engine)
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        assert "deepseek_api_key" not in user_columns

        upgrade(directory=str(MIGRATIONS_DIR))
        inspector = inspect(db.engine)
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        assert "deepseek_api_key" in user_columns
