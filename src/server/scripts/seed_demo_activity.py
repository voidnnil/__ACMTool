"""为当前用户生成可重复的演示用洛谷/AtCoder 活动数据。

只删除该用户以 ``DEMO-`` 开头的 problem_id 和以 ``demo-`` 开头的 contest_id，
不会修改用户账号字段或其它真实数据。
"""

import argparse
import random
import sys
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from sqlalchemy import delete, func, inspect, select
from sqlalchemy.exc import OperationalError

from app import create_app
from app.extensions import db
from app.models import AtCoderContestParticipation, LuoguPassedProblem, User
from app.models.activity import CONTEST_SERIES_KEYS, DIFFICULTY_KEYS

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
UTC = timezone.utc
PROBLEM_ID_PREFIX = "DEMO-"
CONTEST_ID_PREFIX = "demo-"
SERIES_NAMES = {
    "abc": "AtCoder Beginner Contest",
    "arc": "AtCoder Regular Contest",
    "agc": "AtCoder Grand Contest",
}
MIGRATION_HINT = "请先在 src/server 目录运行：flask --app app db upgrade"
USER_HINT = "若尚无用户，再运行：python scripts/init_user.py"
REQUIRED_TABLES = (
    "users",
    "luogu_passed_problems",
    "atcoder_contest_participations",
)


class _DemoDataBuilder:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.problem_sequence = 0
        self.contest_sequence = 0
        self.problems: list[LuoguPassedProblem] = []
        self.contests: list[AtCoderContestParticipation] = []
        self.luogu_days: set[date] = set()
        self.contest_days: set[date] = set()

    def add_problem(
        self, day: date, difficulty_key: str, hour: int, minute: int, second: int
    ) -> None:
        self.problem_sequence += 1
        self.problems.append(
            LuoguPassedProblem(
                problem_id=f"{PROBLEM_ID_PREFIX}P{self.problem_sequence:05d}",
                difficulty_key=difficulty_key,
                first_passed_at=_shanghai_local_to_utc_naive(
                    day, hour, minute, second
                ),
            )
        )
        self.luogu_days.add(day)

    def add_contest(
        self,
        day: date,
        series: str,
        rating_before: int | None,
        rating_after: int | None,
        hour: int,
        minute: int,
        second: int,
    ) -> None:
        self.contest_sequence += 1
        self.contests.append(
            AtCoderContestParticipation(
                contest_id=f"{CONTEST_ID_PREFIX}{series}-{self.contest_sequence:04d}",
                contest_name=f"{SERIES_NAMES[series]} 演示第 {self.contest_sequence} 场（演示）",
                contest_series=series,
                started_at=_shanghai_local_to_utc_naive(
                    day, hour, minute, second
                ),
                rating_before=rating_before,
                rating_after=rating_after,
            )
        )
        self.contest_days.add(day)


def _shanghai_local_to_utc_naive(
    local_day: date, hour: int, minute: int, second: int
) -> datetime:
    local_datetime = datetime.combine(
        local_day, time(hour, minute, second), tzinfo=SHANGHAI_TZ
    )
    return local_datetime.astimezone(UTC).replace(tzinfo=None)


def _add_coverage_activity(builder: _DemoDataBuilder, coverage_day: date) -> None:
    for index, difficulty_key in enumerate(DIFFICULTY_KEYS):
        builder.add_problem(
            coverage_day,
            difficulty_key,
            hour=(index * 3) % 24,
            minute=(index * 7) % 60,
            second=5,
        )

    coverage_contests = (
        ("abc", None, None),
        ("abc", 600, 650),
        ("arc", 800, 840),
        ("arc", 1200, 1260),
        ("agc", 1000, 950),
    )
    for index, (series, rating_before, rating_after) in enumerate(coverage_contests):
        builder.add_contest(
            coverage_day,
            series,
            rating_before,
            rating_after,
            hour=(index * 10) % 24,
            minute=30,
            second=0,
        )


def _add_random_activity(
    builder: _DemoDataBuilder, active_days: list[date]
) -> None:
    rng = builder.rng
    for day in active_days:
        luogu_count = rng.choices([0, 1, 2, 3, 4], weights=[40, 25, 18, 12, 5])[0]
        for _ in range(luogu_count):
            builder.add_problem(
                day,
                rng.choice(DIFFICULTY_KEYS),
                hour=rng.randint(0, 23),
                minute=rng.randint(0, 59),
                second=rng.randint(0, 59),
            )

        contest_count = rng.choices([0, 1, 2], weights=[65, 25, 10])[0]
        for _ in range(contest_count):
            series = rng.choice(CONTEST_SERIES_KEYS)
            if rng.random() < 0.35:
                rating_before = None
                rating_after = None
            else:
                rating_before = rng.randint(0, 1800)
                rating_delta = rng.randint(-150, 180)
                rating_after = max(0, rating_before + rating_delta)
            builder.add_contest(
                day,
                series,
                rating_before,
                rating_after,
                hour=rng.randint(0, 23),
                minute=rng.randint(0, 59),
                second=rng.randint(0, 59),
            )


def _build_demo_data(
    user_id: int, days: int, seed: int
) -> tuple[_DemoDataBuilder, date, date]:
    rng = random.Random(seed)
    builder = _DemoDataBuilder(rng)
    today = datetime.now(SHANGHAI_TZ).date()
    dates = [today - timedelta(days=offset) for offset in range(days)]
    coverage_day = dates[0]
    _add_coverage_activity(builder, coverage_day)

    quiet_day = dates[-1] if days >= 2 else None
    reserved_days = {coverage_day, quiet_day}

    if days >= 3:
        luogu_only_day = dates[1]
        reserved_days.add(luogu_only_day)
        for index in range(2):
            builder.add_problem(
                luogu_only_day,
                DIFFICULTY_KEYS[index],
                hour=10 + index,
                minute=15,
                second=0,
            )
    if days >= 4:
        atcoder_only_day = dates[2]
        reserved_days.add(atcoder_only_day)
        builder.add_contest(
            atcoder_only_day, "abc", None, None, hour=20, minute=0, second=0
        )
        builder.add_contest(
            atcoder_only_day, "agc", 1300, 1360, hour=21, minute=0, second=0
        )

    random_active_days = [day for day in dates if day not in reserved_days]
    _add_random_activity(builder, random_active_days)

    for problem in builder.problems:
        problem.user_id = user_id
    for contest in builder.contests:
        contest.user_id = user_id
    return builder, dates[-1], dates[0]


def _delete_demo_rows(user_id: int) -> None:
    db.session.execute(
        delete(LuoguPassedProblem).where(
            LuoguPassedProblem.user_id == user_id,
            func.substr(
                LuoguPassedProblem.problem_id, 1, len(PROBLEM_ID_PREFIX)
            )
            == PROBLEM_ID_PREFIX,
        )
    )
    db.session.execute(
        delete(AtCoderContestParticipation).where(
            AtCoderContestParticipation.user_id == user_id,
            func.substr(
                AtCoderContestParticipation.contest_id, 1, len(CONTEST_ID_PREFIX)
            )
            == CONTEST_ID_PREFIX,
        )
    )


def _print_statistics(
    username: str,
    days: int,
    builder: _DemoDataBuilder,
    first_day: date,
    last_day: date,
) -> None:
    difficulty_counts = Counter(
        problem.difficulty_key for problem in builder.problems
    )
    series_counts = Counter(contest.contest_series for contest in builder.contests)
    active_days = builder.luogu_days | builder.contest_days
    both_days = builder.luogu_days & builder.contest_days
    rated_contests = [
        contest
        for contest in builder.contests
        if contest.rating_before is not None and contest.rating_after is not None
    ]
    positive_below_800 = sum(
        1
        for contest in rated_contests
        if contest.rating_before < 800 and contest.rating_after > contest.rating_before
    )
    positive_at_least_800 = sum(
        1
        for contest in rated_contests
        if contest.rating_before >= 800 and contest.rating_after > contest.rating_before
    )
    negative = sum(
        1
        for contest in rated_contests
        if contest.rating_after < contest.rating_before
    )
    unrated = len(builder.contests) - len(rated_contests)

    print(
        f"已为用户“{username}”生成 {days} 天演示数据"
        f"（{first_day.isoformat()} ~ {last_day.isoformat()}，Asia/Shanghai）："
    )
    print(f"  洛谷首次通过：{len(builder.problems)} 条")
    print(
        "  难度分布："
        + ", ".join(
            f"{key}={difficulty_counts.get(key, 0)}" for key in DIFFICULTY_KEYS
        )
    )
    print(f"  AtCoder 参赛：{len(builder.contests)} 条")
    print(
        "  系列分布："
        + ", ".join(
            f"{series}={series_counts.get(series, 0)}"
            for series in CONTEST_SERIES_KEYS
        )
    )
    print(
        f"  评分：有 rating {len(rated_contests)} 条（低于 800 正增长 "
        f"{positive_below_800}，高于等于 800 正增长 {positive_at_least_800}，"
        f"负增长 {negative}），无 rating {unrated} 条"
    )
    print(
        f"  活跃日：{len(active_days)} 天，无活动日：{days - len(active_days)} 天，"
        f"同时含洛谷与 AtCoder：{len(both_days)} 天"
    )


def _parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="生成开发演示用随机活动数据（仅清理 DEMO-/demo- 前缀的行）"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=365,
        help="生成最近多少天的数据（默认 365）",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="随机种子，相同种子可复现相同数据（默认 42）",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    arguments = _parse_arguments(argv)
    if arguments.days < 1:
        print("错误：--days 必须为正整数。", file=sys.stderr)
        return 2

    app = create_app()
    with app.app_context():
        missing_tables = [
            table_name
            for table_name in REQUIRED_TABLES
            if not inspect(db.engine).has_table(table_name)
        ]
        if missing_tables:
            print(
                "错误：数据库尚未完成迁移，缺少数据表："
                + ", ".join(missing_tables)
                + "。\n"
                f"{MIGRATION_HINT}\n{USER_HINT}",
                file=sys.stderr,
            )
            return 1

        try:
            user = db.session.scalar(select(User).order_by(User.id).limit(1))
        except OperationalError:
            db.session.rollback()
            print(
                f"错误：无法读取用户表，数据库可能尚未迁移。\n{MIGRATION_HINT}\n{USER_HINT}",
                file=sys.stderr,
            )
            return 1
        if user is None:
            print(
                f"错误：数据库中没有用户，无法生成演示数据。\n{MIGRATION_HINT}\n{USER_HINT}",
                file=sys.stderr,
            )
            return 1

        builder, first_day, last_day = _build_demo_data(
            user.id, arguments.days, arguments.seed
        )
        try:
            _delete_demo_rows(user.id)
            db.session.add_all(builder.problems)
            db.session.add_all(builder.contests)
            db.session.commit()
        except OperationalError:
            db.session.rollback()
            print(
                f"错误：写入演示数据失败，数据库可能尚未迁移。\n{MIGRATION_HINT}\n{USER_HINT}",
                file=sys.stderr,
            )
            return 1

        _print_statistics(
            user.username, arguments.days, builder, first_day, last_day
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
