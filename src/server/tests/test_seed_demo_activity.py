import importlib.util
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from flask_migrate import upgrade
from sqlalchemy import select

from app import create_app
from app.extensions import db
from app.models import AtCoderContestParticipation, LuoguPassedProblem, User
from app.models.activity import CONTEST_SERIES_KEYS, DIFFICULTY_KEYS

SCRIPT_PATH = (
    Path(__file__).resolve().parent.parent / "scripts" / "seed_demo_activity.py"
)
MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
UTC = ZoneInfo("UTC")


@pytest.fixture()
def seed_module():
    spec = importlib.util.spec_from_file_location(
        "seed_demo_activity_script", SCRIPT_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _patch_app(monkeypatch, seed_module, app):
    monkeypatch.setattr(seed_module, "create_app", lambda: app)


def test_seed_requires_migrated_database(
    tmp_path, monkeypatch, capsys, seed_module
):
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'empty.db'}",
        }
    )
    _patch_app(monkeypatch, seed_module, app)

    exit_code = seed_module.main(["--days", "5"])

    assert exit_code == 1
    error = capsys.readouterr().err
    assert "flask --app app db upgrade" in error
    assert "init_user.py" in error


def test_seed_requires_activity_tables(
    tmp_path, monkeypatch, capsys, seed_module
):
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'partial.db'}",
            "JWT_SECRET_KEY": "test-jwt-secret-key-that-is-at-least-32-bytes",
        }
    )
    with app.app_context():
        upgrade(directory=str(MIGRATIONS_DIR), revision="ca373ad15a8c")
    _patch_app(monkeypatch, seed_module, app)

    exit_code = seed_module.main(["--days", "5"])

    assert exit_code == 1
    error = capsys.readouterr().err
    assert "luogu_passed_problems" in error
    assert "atcoder_contest_participations" in error
    assert "flask --app app db upgrade" in error


def test_seed_requires_existing_user(app, monkeypatch, capsys, seed_module):
    _patch_app(monkeypatch, seed_module, app)

    exit_code = seed_module.main(["--days", "30"])

    assert exit_code == 1
    error = capsys.readouterr().err
    assert "init_user.py" in error
    with app.app_context():
        assert db.session.scalar(select(User)) is None


def test_seed_rejects_non_positive_days(app, monkeypatch, seed_module):
    _patch_app(monkeypatch, seed_module, app)

    assert seed_module.main(["--days", "0"]) == 2


def _snapshot_seed_data(app, user_id):
    with app.app_context():
        problems = db.session.scalars(
            select(LuoguPassedProblem)
            .where(LuoguPassedProblem.user_id == user_id)
            .order_by(LuoguPassedProblem.problem_id)
        ).all()
        contests = db.session.scalars(
            select(AtCoderContestParticipation)
            .where(AtCoderContestParticipation.user_id == user_id)
            .order_by(AtCoderContestParticipation.contest_id)
        ).all()
        return (
            [
                (
                    problem.problem_id,
                    problem.difficulty_key,
                    problem.first_passed_at,
                )
                for problem in problems
            ],
            [
                (
                    contest.contest_id,
                    contest.contest_name,
                    contest.contest_series,
                    contest.started_at,
                    contest.rating_before,
                    contest.rating_after,
                )
                for contest in contests
            ],
        )


def test_seed_generates_coverage_cleans_only_demo_rows_and_is_repeatable(
    app, monkeypatch, capsys, seed_module, user_id
):
    with app.app_context():
        user = db.session.get(User, user_id)
        original_username = user.username
        original_password_hash = user.password_hash

        other_user = User(username="other-seed-user")
        other_user.set_password("other-password")
        db.session.add(other_user)
        db.session.flush()
        other_user_id = other_user.id

        db.session.add_all(
            [
                LuoguPassedProblem(
                    user_id=user_id,
                    problem_id="REAL-P1",
                    difficulty_key="red",
                    first_passed_at=datetime(2026, 1, 1, 0, 0, 0),
                ),
                LuoguPassedProblem(
                    user_id=user_id,
                    problem_id="DEMO-old",
                    difficulty_key="red",
                    first_passed_at=datetime(2026, 1, 1, 0, 0, 0),
                ),
                LuoguPassedProblem(
                    user_id=other_user_id,
                    problem_id="DEMO-other",
                    difficulty_key="red",
                    first_passed_at=datetime(2026, 1, 1, 0, 0, 0),
                ),
                AtCoderContestParticipation(
                    user_id=user_id,
                    contest_id="real-contest",
                    contest_name="Real Contest",
                    contest_series="abc",
                    started_at=datetime(2026, 1, 1, 0, 0, 0),
                ),
                AtCoderContestParticipation(
                    user_id=user_id,
                    contest_id="demo-old",
                    contest_name="Old Demo",
                    contest_series="arc",
                    started_at=datetime(2026, 1, 1, 0, 0, 0),
                ),
                AtCoderContestParticipation(
                    user_id=other_user_id,
                    contest_id="demo-other",
                    contest_name="Other Demo",
                    contest_series="agc",
                    started_at=datetime(2026, 1, 1, 0, 0, 0),
                ),
            ]
        )
        db.session.commit()

    _patch_app(monkeypatch, seed_module, app)
    first_exit_code = seed_module.main(["--days", "60", "--seed", "123"])
    first_stdout = capsys.readouterr().out
    first_snapshot = _snapshot_seed_data(app, user_id)

    assert first_exit_code == 0
    assert "洛谷首次通过" in first_stdout
    assert "AtCoder 参赛" in first_stdout
    assert "同时含洛谷与 AtCoder" in first_stdout
    assert "密码" not in first_stdout

    with app.app_context():
        user = db.session.get(User, user_id)
        assert user.username == original_username
        assert user.password_hash == original_password_hash

        current_problems = db.session.scalars(
            select(LuoguPassedProblem).where(LuoguPassedProblem.user_id == user_id)
        ).all()
        current_contests = db.session.scalars(
            select(AtCoderContestParticipation).where(
                AtCoderContestParticipation.user_id == user_id
            )
        ).all()
        assert {problem.problem_id for problem in current_problems} >= {"REAL-P1"}
        assert "DEMO-old" not in {
            problem.problem_id for problem in current_problems
        }
        assert {contest.contest_id for contest in current_contests} >= {
            "real-contest"
        }
        assert "demo-old" not in {
            contest.contest_id for contest in current_contests
        }
        assert {problem.problem_id for problem in current_problems if problem.problem_id.startswith("DEMO-")}
        assert {contest.contest_id for contest in current_contests if contest.contest_id.startswith("demo-")}

        other_problems = db.session.scalars(
            select(LuoguPassedProblem).where(
                LuoguPassedProblem.user_id == other_user_id
            )
        ).all()
        other_contests = db.session.scalars(
            select(AtCoderContestParticipation).where(
                AtCoderContestParticipation.user_id == other_user_id
            )
        ).all()
        assert [problem.problem_id for problem in other_problems] == ["DEMO-other"]
        assert [contest.contest_id for contest in other_contests] == ["demo-other"]

        generated_problems = [
            problem
            for problem in current_problems
            if problem.problem_id.startswith("DEMO-")
        ]
        generated_contests = [
            contest
            for contest in current_contests
            if contest.contest_id.startswith("demo-")
        ]

        assert {problem.difficulty_key for problem in generated_problems} == set(
            DIFFICULTY_KEYS
        )
        assert {contest.contest_series for contest in generated_contests} == set(
            CONTEST_SERIES_KEYS
        )
        assert all(
            contest.contest_id.startswith(
                f"demo-{contest.contest_series}-"
            )
            for contest in generated_contests
        )
        assert all("（演示）" in contest.contest_name for contest in generated_contests)
        assert all(
            contest.rating_before is None and contest.rating_after is None
            for contest in generated_contests
            if contest.rating_before is None or contest.rating_after is None
        )
        assert any(
            contest.rating_before is None and contest.rating_after is None
            for contest in generated_contests
        )

        rated_contests = [
            contest
            for contest in generated_contests
            if contest.rating_before is not None
            and contest.rating_after is not None
        ]
        assert any(
            contest.rating_before < 800
            and contest.rating_after > contest.rating_before
            for contest in rated_contests
        )
        assert any(
            contest.rating_before >= 800
            and contest.rating_after > contest.rating_before
            for contest in rated_contests
        )
        assert any(
            contest.rating_after < contest.rating_before
            for contest in rated_contests
        )

        assert all(
            problem.first_passed_at.tzinfo is None for problem in generated_problems
        )
        assert all(
            contest.started_at.tzinfo is None for contest in generated_contests
        )

        luogu_dates = {
            problem.first_passed_at.replace(tzinfo=UTC)
            .astimezone(SHANGHAI_TZ)
            .date()
            for problem in generated_problems
        }
        contest_dates = {
            contest.started_at.replace(tzinfo=UTC)
            .astimezone(SHANGHAI_TZ)
            .date()
            for contest in generated_contests
        }
        assert luogu_dates & contest_dates
        active_dates = luogu_dates | contest_dates
        assert len(active_dates) < 60

        assert len(luogu_dates | contest_dates) > 1
        assert all(date <= max(luogu_dates | contest_dates) for date in active_dates)

        coverage_problem = next(
            problem
            for problem in generated_problems
            if problem.problem_id == "DEMO-P00001"
        )
        coverage_problem_local_date = (
            coverage_problem.first_passed_at.replace(tzinfo=UTC)
            .astimezone(SHANGHAI_TZ)
            .date()
        )
        assert coverage_problem_local_date == max(active_dates)
        assert coverage_problem.first_passed_at.date() < coverage_problem_local_date

    second_exit_code = seed_module.main(["--days", "60", "--seed", "123"])
    capsys.readouterr()
    second_snapshot = _snapshot_seed_data(app, user_id)

    assert second_exit_code == 0
    assert second_snapshot == first_snapshot
