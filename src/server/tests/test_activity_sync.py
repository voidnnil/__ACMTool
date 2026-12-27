from datetime import datetime

import pytest
from sqlalchemy import select

from app.crawlers import (
    ActivityCrawlError,
    AtCoderContestRecord,
    LuoguPassedProblemData,
)
from app.extensions import db
from app.models import (
    ActivitySyncState,
    AtCoderContestParticipation,
    LuoguPassedProblem,
    LuoguPracticeSnapshot,
    User,
)
from app.services import activity_sync


def _set_accounts(app, user_id, **accounts):
    with app.app_context():
        user = db.session.get(User, user_id)
        for field, value in accounts.items():
            setattr(user, field, value)
        db.session.commit()


def _luogu_problem(problem_id: str, difficulty_key: str):
    return LuoguPassedProblemData(
        problem_id=problem_id,
        difficulty_key=difficulty_key,
    )


def _atcoder_contest(
    contest_id: str,
    *,
    series: str,
    started_at: datetime,
    rating_before: int | None = None,
    rating_after: int | None = None,
):
    return AtCoderContestRecord(
        contest_id=contest_id,
        contest_name=f"Contest {contest_id}",
        series=series,
        started_at=started_at,
        rating_before=rating_before,
        rating_after=rating_after,
    )


def test_luogu_first_sync_is_baseline_and_later_diff_adds_activity(app, user_id):
    first_time = datetime(2026, 12, 27, 15, 50)
    second_time = datetime(2026, 12, 28, 15, 50)
    third_time = datetime(2026, 12, 29, 15, 50)
    _set_accounts(app, user_id, luogu_uid="898989")

    with app.app_context():
        result = activity_sync.sync_luogu_user(
            user_id,
            problems=[
                _luogu_problem("P1", "red"),
                _luogu_problem("P2", "cyan"),
            ],
            now=first_time,
        )

        assert result == {
            "provider": "luogu",
            "account": "898989",
            "fetched_count": 2,
            "baseline": True,
            "baseline_snapshot_count": 2,
            "new_count": 0,
            "difficulty_updated_count": 0,
        }
        snapshots = {
            snapshot.problem_id: snapshot
            for snapshot in db.session.scalars(select(LuoguPracticeSnapshot))
        }
        assert set(snapshots) == {"P1", "P2"}
        assert all(
            snapshot.first_seen_at == first_time
            for snapshot in snapshots.values()
        )
        assert db.session.scalars(select(LuoguPassedProblem)).all() == []
        state = db.session.scalar(select(ActivitySyncState))
        assert state.provider == "luogu"
        assert state.account == "898989"
        assert state.last_synced_at == first_time

        result = activity_sync.sync_luogu_user(
            user_id,
            problems=[
                _luogu_problem("P1", "red"),
                _luogu_problem("P2", "cyan"),
                _luogu_problem("P3", "black"),
            ],
            now=second_time,
        )

        assert result["baseline"] is False
        assert result["new_count"] == 1
        assert result["baseline_snapshot_count"] == 0
        activities = db.session.scalars(select(LuoguPassedProblem)).all()
        assert [(item.problem_id, item.first_passed_at) for item in activities] == [
            ("P3", second_time)
        ]
        assert len(db.session.scalars(select(LuoguPracticeSnapshot)).all()) == 3
        state = db.session.scalar(select(ActivitySyncState))
        assert state.last_synced_at == second_time

        result = activity_sync.sync_luogu_user(
            user_id,
            problems=[
                _luogu_problem("P1", "red"),
                _luogu_problem("P2", "cyan"),
                _luogu_problem("P3", "blue"),
            ],
            now=third_time,
        )

        assert result["new_count"] == 0
        assert result["difficulty_updated_count"] == 1
        assert (
            db.session.scalar(
                select(LuoguPracticeSnapshot).where(
                    LuoguPracticeSnapshot.problem_id == "P3"
                )
            ).difficulty_key
            == "blue"
        )
        activity = db.session.scalar(
            select(LuoguPassedProblem).where(
                LuoguPassedProblem.problem_id == "P3"
            )
        )
        assert activity.difficulty_key == "blue"
        assert activity.first_passed_at == second_time
        assert (
            db.session.scalar(select(ActivitySyncState)).last_synced_at
            == third_time
        )


def test_luogu_empty_baseline_still_initializes_diff(app, user_id):
    first_time = datetime(2026, 12, 27, 15, 50)
    second_time = datetime(2026, 12, 28, 15, 50)
    _set_accounts(app, user_id, luogu_uid="898989")

    with app.app_context():
        result = activity_sync.sync_luogu_user(
            user_id, problems=[], now=first_time
        )
        assert result["baseline"] is True
        assert result["fetched_count"] == 0
        assert db.session.scalar(select(ActivitySyncState)) is not None

        result = activity_sync.sync_luogu_user(
            user_id,
            problems=[_luogu_problem("P1", "red")],
            now=second_time,
        )

        assert result["baseline"] is False
        assert result["new_count"] == 1
        assert db.session.scalars(select(LuoguPassedProblem)).one().problem_id == "P1"


def test_luogu_account_mismatch_clears_and_rebuilds_baseline(app, user_id):
    first_time = datetime(2026, 12, 27, 15, 50)
    second_time = datetime(2026, 12, 28, 15, 50)
    third_time = datetime(2026, 12, 29, 15, 50)
    _set_accounts(app, user_id, luogu_uid="898989")

    with app.app_context():
        activity_sync.sync_luogu_user(
            user_id,
            problems=[_luogu_problem("P1", "red")],
            now=first_time,
        )
        activity_sync.sync_luogu_user(
            user_id,
            problems=[
                _luogu_problem("P1", "red"),
                _luogu_problem("P2", "orange"),
            ],
            now=second_time,
        )
        assert db.session.scalars(select(LuoguPassedProblem)).one().problem_id == "P2"

        user = db.session.get(User, user_id)
        user.luogu_uid = "555555"
        db.session.commit()

        result = activity_sync.sync_luogu_user(
            user_id,
            problems=[_luogu_problem("P9", "green")],
            now=third_time,
        )

        assert result["baseline"] is True
        assert result["fetched_count"] == 1
        assert result["baseline_snapshot_count"] == 1
        snapshots = db.session.scalars(select(LuoguPracticeSnapshot)).all()
        assert [snapshot.problem_id for snapshot in snapshots] == ["P9"]
        assert db.session.scalars(select(LuoguPassedProblem)).all() == []
        state = db.session.scalar(select(ActivitySyncState))
        assert state.account == "555555"
        assert state.last_synced_at == third_time


def test_luogu_fetch_failure_preserves_existing_data(
    app, user_id, monkeypatch
):
    first_time = datetime(2026, 12, 27, 15, 50)
    second_time = datetime(2026, 12, 28, 15, 50)
    _set_accounts(app, user_id, luogu_uid="898989")

    with app.app_context():
        activity_sync.sync_luogu_user(
            user_id,
            problems=[
                _luogu_problem("P1", "red"),
                _luogu_problem("P2", "orange"),
            ],
            now=first_time,
        )

        def _raise_fetch(uid):
            raise ActivityCrawlError("network down")

        monkeypatch.setattr(
            activity_sync, "fetch_luogu_passed_problems", _raise_fetch
        )
        with pytest.raises(ActivityCrawlError, match="network down"):
            activity_sync.sync_luogu_user(user_id, now=second_time)

        assert len(db.session.scalars(select(LuoguPracticeSnapshot)).all()) == 2
        assert db.session.scalars(select(LuoguPassedProblem)).all() == []
        assert (
            db.session.scalar(select(ActivitySyncState)).last_synced_at
            == first_time
        )


def test_luogu_requires_configured_uid(app, user_id):
    with app.app_context():
        with pytest.raises(ValueError, match="未配置洛谷 UID"):
            activity_sync.sync_luogu_user(user_id, problems=[])


def test_atcoder_sync_replaces_all_rows_and_preserves_partial_ratings(
    app, user_id
):
    first_time = datetime(2026, 12, 27, 15, 55)
    second_time = datetime(2026, 12, 28, 15, 55)
    _set_accounts(app, user_id, atcoder_handle="voidname")

    with app.app_context():
        result = activity_sync.sync_atcoder_user(
            user_id,
            contests=[
                _atcoder_contest(
                    "abc320",
                    series="abc",
                    started_at=datetime(2023, 9, 16, 12, 0),
                    rating_before=None,
                    rating_after=54,
                ),
                _atcoder_contest(
                    "arc175",
                    series="arc",
                    started_at=datetime(2024, 3, 24, 12, 0),
                    rating_before=932,
                    rating_after=900,
                ),
            ],
            now=first_time,
        )

        assert result == {
            "provider": "atcoder",
            "account": "voidname",
            "fetched_count": 2,
            "series_counts": {"abc": 1, "arc": 1},
        }
        rows = {
            row.contest_id: row
            for row in db.session.scalars(select(AtCoderContestParticipation))
        }
        assert set(rows) == {"abc320", "arc175"}
        assert rows["abc320"].rating_before is None
        assert rows["abc320"].rating_after == 54
        assert rows["abc320"].contest_series == "abc"
        assert rows["abc320"].started_at == datetime(2023, 9, 16, 12, 0)
        state = db.session.scalar(select(ActivitySyncState))
        assert state.provider == "atcoder"
        assert state.account == "voidname"
        assert state.last_synced_at == first_time

        result = activity_sync.sync_atcoder_user(
            user_id,
            contests=[
                _atcoder_contest(
                    "arc175",
                    series="arc",
                    started_at=datetime(2024, 3, 24, 12, 0),
                    rating_before=932,
                    rating_after=900,
                ),
                _atcoder_contest(
                    "abc343",
                    series="abc",
                    started_at=datetime(2024, 3, 2, 12, 0),
                    rating_before=54,
                    rating_after=109,
                ),
            ],
            now=second_time,
        )

        assert result["fetched_count"] == 2
        rows = {
            row.contest_id: row
            for row in db.session.scalars(select(AtCoderContestParticipation))
        }
        assert set(rows) == {"abc343", "arc175"}
        assert rows["abc343"].rating_before == 54
        assert rows["arc175"].rating_before == 932
        state = db.session.scalar(select(ActivitySyncState))
        assert state.last_synced_at == second_time


def test_atcoder_sync_filters_unknown_series(app, user_id):
    _set_accounts(app, user_id, atcoder_handle="voidname")

    with app.app_context():
        result = activity_sync.sync_atcoder_user(
            user_id,
            contests=[
                _atcoder_contest(
                    "abc320",
                    series="abc",
                    started_at=datetime(2023, 9, 16, 12, 0),
                ),
                _atcoder_contest(
                    "ahc001",
                    series="ahc",
                    started_at=datetime(2023, 9, 17, 12, 0),
                ),
            ],
        )

        assert result["fetched_count"] == 1
        assert result["series_counts"] == {"abc": 1}
        rows = db.session.scalars(select(AtCoderContestParticipation)).all()
        assert [row.contest_id for row in rows] == ["abc320"]


def test_atcoder_fetch_failure_preserves_existing_rows(
    app, user_id, monkeypatch
):
    first_time = datetime(2026, 12, 27, 15, 55)
    second_time = datetime(2026, 12, 28, 15, 55)
    _set_accounts(app, user_id, atcoder_handle="voidname")

    with app.app_context():
        activity_sync.sync_atcoder_user(
            user_id,
            contests=[
                _atcoder_contest(
                    "abc343",
                    series="abc",
                    started_at=datetime(2024, 3, 2, 12, 0),
                    rating_before=54,
                    rating_after=109,
                )
            ],
            now=first_time,
        )

        def _raise_fetch(handle):
            raise ActivityCrawlError("network down")

        monkeypatch.setattr(
            activity_sync, "fetch_atcoder_history", _raise_fetch
        )
        with pytest.raises(ActivityCrawlError, match="network down"):
            activity_sync.sync_atcoder_user(user_id, now=second_time)

        rows = db.session.scalars(select(AtCoderContestParticipation)).all()
        assert [row.contest_id for row in rows] == ["abc343"]
        assert (
            db.session.scalar(select(ActivitySyncState)).last_synced_at
            == first_time
        )


def test_atcoder_requires_configured_handle(app, user_id):
    with app.app_context():
        with pytest.raises(ValueError, match="未配置 AtCoder 用户名"):
            activity_sync.sync_atcoder_user(user_id, contests=[])
