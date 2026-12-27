"""供 DeepSeek 调用的工具定义与执行。"""

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.exc import OperationalError, SQLAlchemyError

from ..crawlers import atcoder as atcoder_crawler
from ..extensions import db
from . import activity as activity_service
from . import important_dates as important_dates_service

ATCODER_CONTESTS_SOURCE_URL = "https://atcoder.jp/contests/"
DEFAULT_RECENT_ACTIVITY_DAYS = 7
MIN_RECENT_ACTIVITY_DAYS = 1
MAX_RECENT_ACTIVITY_DAYS = 366

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "list_important_dates",
            "description": (
                "列出当前用户已保存的全部重要日期（含 id、日期、名称）。"
                "删除前应先调用此工具确认。"
            ),
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_important_date",
            "description": (
                "为当前用户添加一条重要日期。date 使用 YYYY-MM-DD，"
                "name 为 1-120 个字符的事项名称。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": "日期，格式为 YYYY-MM-DD",
                    },
                    "name": {
                        "type": "string",
                        "description": "事项名称，1-120 个字符",
                    },
                },
                "required": ["date", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_important_date",
            "description": (
                "删除当前用户的一条重要日期。必须先用 list_important_dates "
                "获取准确 id，并且只在用户明确要求删除时调用。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {
                        "type": "integer",
                        "description": "重要日期记录的 id",
                    },
                },
                "required": ["id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_recent_activity_summary",
            "description": (
                "获取当前用户最近 N 天的做题与 AtCoder 比赛情况汇总，"
                "包括数量、难度分布、比赛分数与 rating 变化。"
                "days 默认 7，范围 1-366。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {
                        "type": "integer",
                        "description": "最近天数，默认 7，范围 1-366",
                        "minimum": MIN_RECENT_ACTIVITY_DAYS,
                        "maximum": MAX_RECENT_ACTIVITY_DAYS,
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_upcoming_atcoder_contests",
            "description": (
                "实时获取 AtCoder 官方即将举行的比赛列表，"
                "开始时间按 Asia/Shanghai 时区返回。"
            ),
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
]


class LLMToolError(Exception):
    """工具参数或执行错误，消息可直接展示给用户。"""


def fetch_upcoming_atcoder_contests():
    return atcoder_crawler.fetch_upcoming_atcoder_contests()


def _shanghai_now(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(activity_service.SHANGHAI_TZ)
    if now.tzinfo is None:
        return now.replace(tzinfo=activity_service.SHANGHAI_TZ)
    return now.astimezone(activity_service.SHANGHAI_TZ)


def _parse_arguments(raw_arguments: object) -> dict:
    if not isinstance(raw_arguments, str):
        raise LLMToolError("工具参数必须为 JSON 字符串")
    try:
        arguments = json.loads(raw_arguments)
    except json.JSONDecodeError as error:
        raise LLMToolError("工具参数 JSON 格式无效") from error
    if not isinstance(arguments, dict):
        raise LLMToolError("工具参数必须为 JSON 对象")
    return arguments


def _reject_unknown_arguments(arguments: dict, allowed_names: set[str]) -> None:
    unknown_names = sorted(set(arguments) - allowed_names)
    if unknown_names:
        raise LLMToolError(f"未知参数：{', '.join(unknown_names)}")


def _require_integer(arguments: dict, name: str) -> int:
    if name not in arguments:
        raise LLMToolError(f"缺少参数：{name}")
    value = arguments[name]
    if isinstance(value, bool) or not isinstance(value, int):
        raise LLMToolError(f"{name} 必须为整数")
    return value


def _summarize_recent_activity(payload: dict, days: int) -> dict:
    luogu_passed_count = 0
    luogu_score = Decimal("0")
    difficulty_counts: Counter[str] = Counter()
    atcoder_contests: list[dict] = []
    atcoder_base_score = Decimal("0")
    atcoder_rating_extra_score = Decimal("0")
    atcoder_score = Decimal("0")
    rating_changes: list[int] = []
    total_score = Decimal("0")
    daily = []

    for day in sorted(payload["days"], key=lambda item: item["date"]):
        total_score += Decimal(str(day["score"]))
        luogu = day["luogu"]
        luogu_passed_count += luogu["passed_count"]
        luogu_score += Decimal(str(luogu["score"]))
        for difficulty in luogu["by_difficulty"]:
            difficulty_counts[difficulty["key"]] += difficulty["count"]

        atcoder = day["atcoder"]
        atcoder_base_score += Decimal(str(atcoder["base_score"]))
        atcoder_rating_extra_score += Decimal(
            str(atcoder["rating_extra_score"])
        )
        atcoder_score += Decimal(str(atcoder["score"]))
        for contest in atcoder["contests"]:
            atcoder_contests.append(contest)
            if contest["rating_change"] is not None:
                rating_changes.append(contest["rating_change"])

        daily.append(
            {
                "date": day["date"],
                "score": day["score"],
                "luogu_passed_count": luogu["passed_count"],
                "atcoder_contest_count": atcoder["contest_count"],
            }
        )

    by_difficulty = []
    for key, label, weight in activity_service.DIFFICULTY_SPECS:
        count = difficulty_counts.get(key, 0)
        if count == 0:
            continue
        by_difficulty.append(
            {
                "key": key,
                "label": label,
                "count": count,
                "weight": weight,
                "score": float(Decimal(weight) * count),
            }
        )

    return {
        "from": payload["from"],
        "to": payload["to"],
        "days": days,
        "active_days_count": len(payload["days"]),
        "total_score": float(total_score),
        "luogu": {
            "passed_count": luogu_passed_count,
            "score": float(luogu_score),
            "by_difficulty": by_difficulty,
        },
        "atcoder": {
            "contest_count": len(atcoder_contests),
            "base_score": float(atcoder_base_score),
            "rating_extra_score": float(atcoder_rating_extra_score),
            "score": float(atcoder_score),
            "rating_change": (
                sum(rating_changes) if rating_changes else None
            ),
            "contests": atcoder_contests,
        },
        "daily": daily,
    }


def _list_important_dates(user_id: int, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, set())
    return {"important_dates": important_dates_service.list_important_dates(user_id)}


def _add_important_date(user_id: int, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, {"date", "name"})
    for field_name in ("date", "name"):
        if field_name not in arguments:
            raise LLMToolError(f"缺少参数：{field_name}")
    important_date = important_dates_service.create_important_date(
        user_id, arguments
    )
    return {"important_date": important_date}


def _delete_important_date(user_id: int, arguments: dict) -> dict:
    _reject_unknown_arguments(arguments, {"id"})
    important_date_id = _require_integer(arguments, "id")
    deleted = important_dates_service.delete_important_date(
        user_id, important_date_id
    )
    if not deleted:
        raise LLMToolError("重要日期不存在")
    return {"deleted": True, "id": important_date_id}


def _get_recent_activity_summary(
    user_id: int, arguments: dict, now: datetime | None
) -> dict:
    _reject_unknown_arguments(arguments, {"days"})
    days = arguments.get("days", DEFAULT_RECENT_ACTIVITY_DAYS)
    if isinstance(days, bool) or not isinstance(days, int):
        raise LLMToolError("days 必须为整数")
    if not MIN_RECENT_ACTIVITY_DAYS <= days <= MAX_RECENT_ACTIVITY_DAYS:
        raise LLMToolError(
            f"days 必须在 {MIN_RECENT_ACTIVITY_DAYS} 到 "
            f"{MAX_RECENT_ACTIVITY_DAYS} 之间"
        )

    today = _shanghai_now(now).date()
    date_from = today - timedelta(days=days - 1)
    payload = activity_service.get_activity_heatmap(
        user_id,
        date_from.isoformat(),
        today.isoformat(),
        today=today,
    )
    return _summarize_recent_activity(payload, days)


def _get_upcoming_atcoder_contests(
    arguments: dict, now: datetime | None
) -> dict:
    _reject_unknown_arguments(arguments, set())
    competitions = fetch_upcoming_atcoder_contests()
    current = _shanghai_now(now)
    return {
        "source": ATCODER_CONTESTS_SOURCE_URL,
        "fetched_at": current.astimezone(timezone.utc).isoformat(),
        "timezone": "Asia/Shanghai",
        "contests": [
            {
                "contest_id": contest.contest_id,
                "contest_name": contest.contest_name,
                "series": contest.series,
                "start_time": (
                    contest.starts_at_utc.replace(tzinfo=timezone.utc)
                    .astimezone(activity_service.SHANGHAI_TZ)
                    .isoformat()
                ),
                "duration_minutes": contest.duration_minutes,
                "rated_range": contest.rated_range,
                "url": contest.url,
            }
            for contest in competitions
        ],
    }


_TOOL_HANDLERS = {
    "list_important_dates": lambda user_id, arguments, now: _list_important_dates(
        user_id, arguments
    ),
    "add_important_date": lambda user_id, arguments, now: _add_important_date(
        user_id, arguments
    ),
    "delete_important_date": lambda user_id, arguments, now: _delete_important_date(
        user_id, arguments
    ),
    "get_recent_activity_summary": _get_recent_activity_summary,
    "get_upcoming_atcoder_contests": lambda user_id, arguments, now: (
        _get_upcoming_atcoder_contests(arguments, now)
    ),
}


def execute_llm_tool(
    user_id: int,
    tool_name: object,
    raw_arguments: object,
    *,
    now: datetime | None = None,
) -> dict:
    try:
        if not isinstance(tool_name, str) or tool_name not in _TOOL_HANDLERS:
            raise LLMToolError(f"未知工具：{tool_name}")
        arguments = _parse_arguments(raw_arguments)
        return _TOOL_HANDLERS[tool_name](user_id, arguments, now)
    except (LLMToolError, ValueError, atcoder_crawler.ActivityCrawlError) as error:
        return {"error": str(error) or "工具执行失败"}
    except OperationalError:
        db.session.rollback()
        raise
    except SQLAlchemyError:
        db.session.rollback()
        return {"error": "数据库操作失败，请稍后重试"}
    except Exception:
        return {"error": "工具执行失败，请稍后重试"}
