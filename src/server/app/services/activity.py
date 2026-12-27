import re
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select

from ..extensions import db
from ..models import AtCoderContestParticipation, LuoguPassedProblem
from ..models.activity import CONTEST_SERIES_KEYS

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
UTC = timezone.utc

DIFFICULTY_SPECS = (
    ("unknown", "暂无评定", 1),
    ("red", "红", 1),
    ("orange", "橙", 2),
    ("yellow", "黄", 5),
    ("green", "绿", 8),
    ("cyan", "青", 12),
    ("blue", "蓝", 18),
    ("purple", "紫", 35),
    ("black", "黑", 50),
)
SERIES_BASE_SCORES = {
    "abc": Decimal("5"),
    "arc": Decimal("10"),
    "agc": Decimal("15"),
}
RATING_EXTRA_RATE_BELOW_800 = Decimal("0.1")
RATING_EXTRA_RATE_AT_LEAST_800 = Decimal("0.5")
RATING_THRESHOLD = 800
DEFAULT_RANGE_DAYS = 183
_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_activity_date(raw_value: str) -> date:
    if not isinstance(raw_value, str) or _DATE_PATTERN.fullmatch(raw_value) is None:
        raise ValueError("日期格式必须为 YYYY-MM-DD")
    try:
        return date.fromisoformat(raw_value)
    except ValueError as error:
        raise ValueError("日期无效，格式必须为 YYYY-MM-DD") from error


def resolve_activity_date_range(
    raw_from: str | None,
    raw_to: str | None,
    *,
    today: date | None = None,
) -> tuple[date, date]:
    today = today or datetime.now(SHANGHAI_TZ).date()
    date_to = parse_activity_date(raw_to) if raw_to is not None else today
    if raw_from is not None:
        date_from = parse_activity_date(raw_from)
    else:
        date_from = date_to - timedelta(days=DEFAULT_RANGE_DAYS - 1)
    if date_from > date_to:
        raise ValueError("起始日期不能晚于结束日期")
    return date_from, date_to


def _shanghai_day_start_utc(day: date) -> datetime:
    local_start = datetime.combine(day, time.min, tzinfo=SHANGHAI_TZ)
    return local_start.astimezone(UTC).replace(tzinfo=None)


def _utc_to_shanghai_date(utc_naive: datetime) -> date:
    return utc_naive.replace(tzinfo=UTC).astimezone(SHANGHAI_TZ).date()


def _format_utc_timestamp(utc_naive: datetime) -> str:
    return utc_naive.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")


def _rating_extra_score(rating_before: int | None, rating_after: int | None) -> Decimal:
    if rating_before is None or rating_after is None or rating_after <= rating_before:
        return Decimal("0")
    rating_gain = rating_after - rating_before
    rate = (
        RATING_EXTRA_RATE_BELOW_800
        if rating_before < RATING_THRESHOLD
        else RATING_EXTRA_RATE_AT_LEAST_800
    )
    return Decimal(rating_gain) * rate


def _build_contest_payload(contest: AtCoderContestParticipation) -> dict:
    base_score = SERIES_BASE_SCORES[contest.contest_series]
    rating_extra_score = _rating_extra_score(
        contest.rating_before, contest.rating_after
    )
    rating_change = (
        contest.rating_after - contest.rating_before
        if contest.rating_before is not None and contest.rating_after is not None
        else None
    )
    return {
        "contest_id": contest.contest_id,
        "contest_name": contest.contest_name,
        "series": contest.contest_series,
        "started_at": _format_utc_timestamp(contest.started_at),
        "rating_before": contest.rating_before,
        "rating_after": contest.rating_after,
        "rating_change": rating_change,
        "base_score": float(base_score),
        "rating_extra_score": float(rating_extra_score),
        "score": float(base_score + rating_extra_score),
    }


def _build_luogu_payload(
    records: list[LuoguPassedProblem],
) -> tuple[dict, Decimal]:
    difficulty_counts = Counter(record.difficulty_key for record in records)
    by_difficulty = []
    total_score = Decimal("0")
    for key, label, weight in DIFFICULTY_SPECS:
        count = difficulty_counts.get(key, 0)
        if count == 0:
            continue
        score = weight * count
        total_score += score
        by_difficulty.append(
            {
                "key": key,
                "label": label,
                "count": count,
                "weight": weight,
                "score": float(score),
            }
        )
    payload = {
        "passed_count": len(records),
        "score": float(total_score),
        "by_difficulty": by_difficulty,
    }
    return payload, total_score


def _build_atcoder_payload(
    contests: list[AtCoderContestParticipation],
) -> tuple[dict, Decimal]:
    contest_payloads = [
        _build_contest_payload(contest)
        for contest in sorted(contests, key=lambda item: (item.started_at, item.contest_id))
    ]
    base_score = sum(
        (SERIES_BASE_SCORES[contest.contest_series] for contest in contests),
        Decimal("0"),
    )
    rating_extra_score = sum(
        (
            _rating_extra_score(contest.rating_before, contest.rating_after)
            for contest in contests
        ),
        Decimal("0"),
    )
    rating_changes = [
        contest.rating_after - contest.rating_before
        for contest in contests
        if contest.rating_before is not None and contest.rating_after is not None
    ]
    total_score = base_score + rating_extra_score
    payload = {
        "contest_count": len(contests),
        "base_score": float(base_score),
        "rating_extra_score": float(rating_extra_score),
        "score": float(total_score),
        "rating_change": sum(rating_changes) if rating_changes else None,
        "contests": contest_payloads,
    }
    return payload, total_score


def build_activity_heatmap(
    user_id: int, date_from: date, date_to: date
) -> dict:
    start_utc = _shanghai_day_start_utc(date_from)
    end_utc = _shanghai_day_start_utc(date_to + timedelta(days=1))

    luogu_records = db.session.scalars(
        select(LuoguPassedProblem)
        .where(
            LuoguPassedProblem.user_id == user_id,
            LuoguPassedProblem.first_passed_at >= start_utc,
            LuoguPassedProblem.first_passed_at < end_utc,
        )
        .order_by(LuoguPassedProblem.first_passed_at)
    ).all()
    atcoder_contests = db.session.scalars(
        select(AtCoderContestParticipation)
        .where(
            AtCoderContestParticipation.user_id == user_id,
            AtCoderContestParticipation.contest_series.in_(CONTEST_SERIES_KEYS),
            AtCoderContestParticipation.started_at >= start_utc,
            AtCoderContestParticipation.started_at < end_utc,
        )
        .order_by(
            AtCoderContestParticipation.started_at,
            AtCoderContestParticipation.contest_id,
        )
    ).all()

    luogu_by_date: dict[date, list[LuoguPassedProblem]] = defaultdict(list)
    for record in luogu_records:
        luogu_by_date[_utc_to_shanghai_date(record.first_passed_at)].append(record)
    contests_by_date: dict[date, list[AtCoderContestParticipation]] = defaultdict(list)
    for contest in atcoder_contests:
        contests_by_date[_utc_to_shanghai_date(contest.started_at)].append(contest)

    active_dates = sorted(set(luogu_by_date) | set(contests_by_date))
    days = []
    max_score = Decimal("0")
    for active_date in active_dates:
        luogu_payload, luogu_score = _build_luogu_payload(
            luogu_by_date.get(active_date, [])
        )
        atcoder_payload, atcoder_score = _build_atcoder_payload(
            contests_by_date.get(active_date, [])
        )
        day_score = luogu_score + atcoder_score
        max_score = max(max_score, day_score)
        days.append(
            {
                "date": active_date.isoformat(),
                "score": float(day_score),
                "luogu": luogu_payload,
                "atcoder": atcoder_payload,
            }
        )

    return {
        "from": date_from.isoformat(),
        "to": date_to.isoformat(),
        "max_score": float(max_score),
        "days": days,
    }


def get_activity_heatmap(
    user_id: int,
    raw_from: str | None,
    raw_to: str | None,
    *,
    today: date | None = None,
) -> dict:
    date_from, date_to = resolve_activity_date_range(
        raw_from, raw_to, today=today
    )
    return build_activity_heatmap(user_id, date_from, date_to)
