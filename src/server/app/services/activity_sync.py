"""活动数据同步与逐日差分。"""

from collections import Counter
from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import delete, select, update

from ..crawlers import (
    ActivityCrawlError,
    AtCoderContestRecord,
    LuoguPassedProblemData,
    fetch_atcoder_history,
    fetch_luogu_passed_problems,
)
from ..extensions import db
from ..models import (
    ActivitySyncState,
    AtCoderContestParticipation,
    LuoguPassedProblem,
    LuoguPracticeSnapshot,
    User,
)
from ..models.activity import CONTEST_SERIES_KEYS

LUOGU_PROVIDER = "luogu"
ATCODER_PROVIDER = "atcoder"


def _normalize_sync_time(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc).replace(tzinfo=None)
    if now.tzinfo is not None:
        return now.astimezone(timezone.utc).replace(tzinfo=None)
    return now


def _get_user(user_id: int) -> User:
    user = db.session.get(User, user_id)
    if user is None:
        raise ValueError("用户不存在")
    return user


def _get_sync_state(user_id: int, provider: str) -> ActivitySyncState | None:
    return db.session.scalar(
        select(ActivitySyncState).where(
            ActivitySyncState.user_id == user_id,
            ActivitySyncState.provider == provider,
        )
    )


def clear_luogu_account_data(user_id: int) -> None:
    """清除用户已抓取的洛谷基线、活动记录与同步状态。"""
    db.session.execute(
        delete(LuoguPassedProblem).where(LuoguPassedProblem.user_id == user_id)
    )
    db.session.execute(
        delete(LuoguPracticeSnapshot).where(
            LuoguPracticeSnapshot.user_id == user_id
        )
    )
    db.session.execute(
        delete(ActivitySyncState).where(
            ActivitySyncState.user_id == user_id,
            ActivitySyncState.provider == LUOGU_PROVIDER,
        )
    )


def clear_atcoder_account_data(user_id: int) -> None:
    """清除用户已抓取的 AtCoder 比赛记录与同步状态。"""
    db.session.execute(
        delete(AtCoderContestParticipation).where(
            AtCoderContestParticipation.user_id == user_id
        )
    )
    db.session.execute(
        delete(ActivitySyncState).where(
            ActivitySyncState.user_id == user_id,
            ActivitySyncState.provider == ATCODER_PROVIDER,
        )
    )


def sync_luogu_user(
    user_id: int,
    *,
    problems: Sequence[LuoguPassedProblemData] | None = None,
    now: datetime | None = None,
) -> dict[str, object]:
    """同步洛谷通过题目，并把新增通过题目记入当天活动。

    洛谷练习页只提供当前通过题目列表，没有通过时间。首次同步（基线）只
    保存当前集合，不伪造历史日期；之后每天比较集合，新增项才写入活动。
    """
    user = _get_user(user_id)
    uid = (user.luogu_uid or "").strip()
    if not uid:
        raise ValueError("未配置洛谷 UID")

    fetched_problems = (
        list(fetch_luogu_passed_problems(uid))
        if problems is None
        else list(problems)
    )
    sync_time = _normalize_sync_time(now)
    problems_by_id = {
        problem.problem_id: problem for problem in fetched_problems
    }

    try:
        state = _get_sync_state(user.id, LUOGU_PROVIDER)
        if state is not None and state.account != uid:
            clear_luogu_account_data(user.id)
            db.session.flush()
            state = None
        baseline = state is None

        snapshots_by_problem_id = {
            snapshot.problem_id: snapshot
            for snapshot in db.session.scalars(
                select(LuoguPracticeSnapshot).where(
                    LuoguPracticeSnapshot.user_id == user.id
                )
            )
        }

        baseline_snapshot_count = 0
        new_count = 0
        difficulty_updated_count = 0

        for problem_id, problem in problems_by_id.items():
            existing_snapshot = snapshots_by_problem_id.get(problem_id)
            if existing_snapshot is not None:
                if existing_snapshot.difficulty_key != problem.difficulty_key:
                    existing_snapshot.difficulty_key = problem.difficulty_key
                    db.session.execute(
                        update(LuoguPassedProblem)
                        .where(
                            LuoguPassedProblem.user_id == user.id,
                            LuoguPassedProblem.problem_id == problem_id,
                        )
                        .values(difficulty_key=problem.difficulty_key)
                    )
                    difficulty_updated_count += 1
                continue

            db.session.add(
                LuoguPracticeSnapshot(
                    user_id=user.id,
                    problem_id=problem_id,
                    difficulty_key=problem.difficulty_key,
                    first_seen_at=sync_time,
                )
            )
            if baseline:
                baseline_snapshot_count += 1
            else:
                db.session.add(
                    LuoguPassedProblem(
                        user_id=user.id,
                        problem_id=problem_id,
                        difficulty_key=problem.difficulty_key,
                        first_passed_at=sync_time,
                    )
                )
                new_count += 1

        if state is None:
            db.session.add(
                ActivitySyncState(
                    user_id=user.id,
                    provider=LUOGU_PROVIDER,
                    account=uid,
                    last_synced_at=sync_time,
                )
            )
        else:
            state.account = uid
            state.last_synced_at = sync_time

        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    return {
        "provider": LUOGU_PROVIDER,
        "account": uid,
        "fetched_count": len(problems_by_id),
        "baseline": baseline,
        "baseline_snapshot_count": baseline_snapshot_count,
        "new_count": new_count,
        "difficulty_updated_count": difficulty_updated_count,
    }


def sync_atcoder_user(
    user_id: int,
    *,
    contests: Sequence[AtCoderContestRecord] | None = None,
    now: datetime | None = None,
) -> dict[str, object]:
    """用 AtCoder 当前完整比赛记录替换该用户的比赛活动。"""
    user = _get_user(user_id)
    handle = (user.atcoder_handle or "").strip()
    if not handle:
        raise ValueError("未配置 AtCoder 用户名")

    fetched_contests = (
        list(fetch_atcoder_history(handle)) if contests is None else list(contests)
    )
    contests_by_id: dict[str, AtCoderContestRecord] = {}
    for contest in fetched_contests:
        if contest.series not in CONTEST_SERIES_KEYS:
            continue
        contests_by_id[contest.contest_id] = contest
    sync_time = _normalize_sync_time(now)

    try:
        db.session.execute(
            delete(AtCoderContestParticipation).where(
                AtCoderContestParticipation.user_id == user.id
            )
        )
        db.session.add_all(
            AtCoderContestParticipation(
                user_id=user.id,
                contest_id=contest.contest_id,
                contest_name=contest.contest_name,
                contest_series=contest.series,
                started_at=contest.started_at,
                rating_before=contest.rating_before,
                rating_after=contest.rating_after,
            )
            for contest in contests_by_id.values()
        )

        state = _get_sync_state(user.id, ATCODER_PROVIDER)
        if state is None:
            db.session.add(
                ActivitySyncState(
                    user_id=user.id,
                    provider=ATCODER_PROVIDER,
                    account=handle,
                    last_synced_at=sync_time,
                )
            )
        else:
            state.account = handle
            state.last_synced_at = sync_time

        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    series_counts = Counter(
        contest.series for contest in contests_by_id.values()
    )
    return {
        "provider": ATCODER_PROVIDER,
        "account": handle,
        "fetched_count": len(contests_by_id),
        "series_counts": dict(sorted(series_counts.items())),
    }


__all__ = [
    "ActivityCrawlError",
    "LUOGU_PROVIDER",
    "ATCODER_PROVIDER",
    "clear_atcoder_account_data",
    "clear_luogu_account_data",
    "sync_atcoder_user",
    "sync_luogu_user",
]
