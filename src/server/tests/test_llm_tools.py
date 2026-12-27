import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.crawlers import ActivityCrawlError, AtCoderUpcomingContest
from app.extensions import db
from app.models import (
    AtCoderContestParticipation,
    ImportantDate,
    LuoguPassedProblem,
    User,
)
from app.services import llm_tools

PASSWORD = "correct-password"
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
FIXED_NOW = datetime(2026, 12, 27, 12, 0, tzinfo=SHANGHAI_TZ)


@pytest.fixture()
def ctx(app):
    with app.app_context():
        yield


def _call(user_id, tool_name, arguments="{}", *, now=None):
    if isinstance(arguments, dict):
        arguments = json.dumps(arguments, ensure_ascii=False)
    return llm_tools.execute_llm_tool(
        user_id, tool_name, arguments, now=now
    )


def _to_utc_naive(local_datetime: tuple[int, int, int, int, int]) -> datetime:
    year, month, day, hour, minute = local_datetime
    return (
        datetime(year, month, day, hour, minute, tzinfo=SHANGHAI_TZ)
        .astimezone(timezone.utc)
        .replace(tzinfo=None)
    )


def _create_other_user() -> User:
    other_user = User(username="other-user")
    other_user.set_password(PASSWORD)
    db.session.add(other_user)
    db.session.commit()
    return other_user


def test_list_add_delete_important_dates(ctx, user_id):
    assert _call(user_id, "list_important_dates", "{}") == {
        "important_dates": []
    }

    added = _call(
        user_id,
        "add_important_date",
        {"date": "2026-05-01", "name": "  期中考试  "},
    )
    assert set(added) == {"important_date"}
    created = added["important_date"]
    assert created["date"] == "2026-05-01"
    assert created["name"] == "期中考试"

    stored = db.session.get(ImportantDate, created["id"])
    assert stored.user_id == user_id
    assert stored.date == date(2026, 5, 1)

    assert _call(user_id, "list_important_dates", "{}") == {
        "important_dates": [created]
    }
    assert _call(
        user_id, "delete_important_date", {"id": created["id"]}
    ) == {"deleted": True, "id": created["id"]}
    assert db.session.get(ImportantDate, created["id"]) is None
    assert _call(user_id, "list_important_dates", "{}") == {
        "important_dates": []
    }


def test_important_date_tools_are_scoped_to_current_user(ctx, user_id):
    other_user = _create_other_user()
    other_record = ImportantDate(
        user_id=other_user.id,
        date=date(2026, 6, 1),
        name="他人的事项",
    )
    db.session.add(other_record)
    db.session.commit()

    assert _call(user_id, "list_important_dates", "{}") == {
        "important_dates": []
    }
    added = _call(
        user_id,
        "add_important_date",
        {"date": "2026-06-02", "name": "我的事项"},
    )
    created = added["important_date"]
    stored = db.session.get(ImportantDate, created["id"])
    assert stored.user_id == user_id

    failed_delete = _call(
        user_id, "delete_important_date", {"id": other_record.id}
    )
    assert "error" in failed_delete
    assert db.session.get(ImportantDate, other_record.id) is not None

    assert _call(user_id, "list_important_dates", "{}") == {
        "important_dates": [created]
    }
    assert _call(
        other_user.id, "list_important_dates", "{}"
    ) == {
        "important_dates": [
            {"id": other_record.id, "date": "2026-06-01", "name": "他人的事项"}
        ]
    }


@pytest.mark.parametrize(
    ("arguments", "fragment"),
    [
        ({}, "缺少参数：date"),
        ({"date": "2026-01-01"}, "缺少参数：name"),
        ({"name": "事项"}, "缺少参数：date"),
        (
            {"date": "2026-01-01", "name": "事项", "user_id": 2},
            "未知参数",
        ),
        ({"date": "2026-02-30", "name": "事项"}, "日期无效"),
        ({"date": "2026-1-1", "name": "事项"}, "YYYY-MM-DD"),
        ({"date": 20260101, "name": "事项"}, "日期格式"),
        ({"date": "2026-01-01", "name": ""}, "name 不能为空"),
        ({"date": "2026-01-01", "name": "   "}, "name 不能为空"),
        ({"date": "2026-01-01", "name": "a" * 121}, "name 长度不能超过"),
        ({"date": "2026-01-01", "name": 123}, "name 必须为字符串"),
    ],
)
def test_add_important_date_rejects_invalid_arguments(
    ctx, user_id, arguments, fragment
):
    result = _call(user_id, "add_important_date", arguments)

    assert fragment in result["error"]
    assert _call(user_id, "list_important_dates", "{}") == {
        "important_dates": []
    }


@pytest.mark.parametrize(
    ("arguments", "fragment"),
    [
        ({}, "缺少参数：id"),
        ({"id": True}, "id 必须为整数"),
        ({"id": "1"}, "id 必须为整数"),
        ({"id": 1.0}, "id 必须为整数"),
        ({"id": None}, "id 必须为整数"),
        ({"id": [1]}, "id 必须为整数"),
        ({"id": 1, "user_id": 2}, "未知参数"),
        ({"id": 0}, "重要日期不存在"),
        ({"id": 999999}, "重要日期不存在"),
    ],
)
def test_delete_important_date_rejects_invalid_arguments(
    ctx, user_id, arguments, fragment
):
    result = _call(user_id, "delete_important_date", arguments)

    assert fragment in result["error"]


@pytest.mark.parametrize(
    ("tool_name", "raw_arguments", "fragment"),
    [
        ("list_important_dates", None, "JSON 字符串"),
        ("list_important_dates", {}, "JSON 字符串"),
        ("list_important_dates", "not-json", "JSON 格式无效"),
        ("list_important_dates", "[]", "JSON 对象"),
        ("list_important_dates", "null", "JSON 对象"),
        ("list_important_dates", '{"extra": 1}', "未知参数：extra"),
        ("not_a_registered_tool", "{}", "未知工具"),
        (None, "{}", "未知工具"),
    ],
)
def test_execute_tool_handles_bad_tool_names_and_arguments(
    ctx, user_id, tool_name, raw_arguments, fragment
):
    result = llm_tools.execute_llm_tool(user_id, tool_name, raw_arguments)

    assert fragment in result["error"]


@pytest.mark.parametrize(
    ("arguments", "fragment"),
    [
        ({"days": 0}, "days 必须在"),
        ({"days": 367}, "days 必须在"),
        ({"days": -1}, "days 必须在"),
        ({"days": "7"}, "days 必须为整数"),
        ({"days": 7.0}, "days 必须为整数"),
        ({"days": True}, "days 必须为整数"),
        ({"days": None}, "days 必须为整数"),
        ({"days": [7]}, "days 必须为整数"),
        ({"days": 7, "extra": 1}, "未知参数"),
        ({"user_id": 2}, "未知参数"),
    ],
)
def test_recent_activity_rejects_invalid_arguments(
    ctx, user_id, arguments, fragment
):
    result = _call(
        user_id, "get_recent_activity_summary", arguments, now=FIXED_NOW
    )

    assert fragment in result["error"]


def test_recent_activity_defaults_to_seven_days(ctx, user_id):
    result = _call(user_id, "get_recent_activity_summary", {}, now=FIXED_NOW)

    assert result == {
        "from": "2026-12-21",
        "to": "2026-12-27",
        "days": 7,
        "active_days_count": 0,
        "total_score": 0.0,
        "luogu": {
            "passed_count": 0,
            "score": 0.0,
            "by_difficulty": [],
        },
        "atcoder": {
            "contest_count": 0,
            "base_score": 0.0,
            "rating_extra_score": 0.0,
            "score": 0.0,
            "rating_change": None,
            "contests": [],
        },
        "daily": [],
    }


def test_recent_activity_accepts_one_and_366_days(ctx, user_id):
    today = FIXED_NOW.date()
    cases = [
        (1, today, today),
        (366, today - timedelta(days=365), today),
    ]
    for days, expected_from, expected_to in cases:
        result = _call(
            user_id,
            "get_recent_activity_summary",
            {"days": days},
            now=FIXED_NOW,
        )

        assert result["from"] == expected_from.isoformat()
        assert result["to"] == expected_to.isoformat()
        assert result["days"] == days
        assert result["active_days_count"] == 0


def _add_activity(db_user_id, other_user_id):
    for problem_id, difficulty_key, local_datetime in [
        ("P_red", "red", (2026, 12, 21, 0, 30)),
        ("P_green_1", "green", (2026, 12, 25, 10, 0)),
        ("P_green_2", "green", (2026, 12, 25, 23, 30)),
        ("P_black", "black", (2026, 12, 26, 8, 0)),
        ("P_before", "red", (2026, 12, 20, 23, 59)),
        ("P_after", "blue", (2026, 12, 28, 0, 1)),
    ]:
        db.session.add(
            LuoguPassedProblem(
                user_id=db_user_id,
                problem_id=problem_id,
                difficulty_key=difficulty_key,
                first_passed_at=_to_utc_naive(local_datetime),
            )
        )
    for contest_id, series, local_datetime, rating_before, rating_after in [
        ("abc100", "abc", (2026, 12, 24, 10, 0), 700, 800),
        ("arc100", "arc", (2026, 12, 26, 10, 0), 1000, 1050),
        ("agc100", "agc", (2026, 12, 26, 20, 0), None, None),
        ("abc99", "abc", (2026, 12, 20, 10, 0), 1200, 1250),
    ]:
        db.session.add(
            AtCoderContestParticipation(
                user_id=db_user_id,
                contest_id=contest_id,
                contest_name=f"Contest {contest_id}",
                contest_series=series,
                started_at=_to_utc_naive(local_datetime),
                rating_before=rating_before,
                rating_after=rating_after,
            )
        )
    db.session.add(
        LuoguPassedProblem(
            user_id=other_user_id,
            problem_id="P_other_user",
            difficulty_key="red",
            first_passed_at=_to_utc_naive((2026, 12, 22, 10, 0)),
        )
    )
    db.session.add(
        AtCoderContestParticipation(
            user_id=other_user_id,
            contest_id="arc101",
            contest_name="Contest arc101",
            contest_series="arc",
            started_at=_to_utc_naive((2026, 12, 25, 10, 0)),
            rating_before=1500,
            rating_after=1550,
        )
    )
    db.session.add(
        ImportantDate(
            user_id=db_user_id,
            date=date(2026, 12, 22),
            name="不计入活动汇总",
        )
    )
    db.session.commit()


def test_recent_activity_aggregates_days_difficulty_scores_and_ratings(
    ctx, user_id
):
    other_user = _create_other_user()
    _add_activity(user_id, other_user.id)

    result = _call(
        user_id,
        "get_recent_activity_summary",
        {"days": 7},
        now=FIXED_NOW,
    )

    assert result == {
        "from": "2026-12-21",
        "to": "2026-12-27",
        "days": 7,
        "active_days_count": 4,
        "total_score": 132.0,
        "luogu": {
            "passed_count": 4,
            "score": 67.0,
            "by_difficulty": [
                {"key": "red", "label": "红", "count": 1, "weight": 1, "score": 1.0},
                {
                    "key": "green",
                    "label": "绿",
                    "count": 2,
                    "weight": 8,
                    "score": 16.0,
                },
                {
                    "key": "black",
                    "label": "黑",
                    "count": 1,
                    "weight": 50,
                    "score": 50.0,
                },
            ],
        },
        "atcoder": {
            "contest_count": 3,
            "base_score": 30.0,
            "rating_extra_score": 35.0,
            "score": 65.0,
            "rating_change": 150,
            "contests": [
                {
                    "contest_id": "abc100",
                    "contest_name": "Contest abc100",
                    "series": "abc",
                    "started_at": "2026-12-24T02:00:00Z",
                    "rating_before": 700,
                    "rating_after": 800,
                    "rating_change": 100,
                    "base_score": 5.0,
                    "rating_extra_score": 10.0,
                    "score": 15.0,
                },
                {
                    "contest_id": "arc100",
                    "contest_name": "Contest arc100",
                    "series": "arc",
                    "started_at": "2026-12-26T02:00:00Z",
                    "rating_before": 1000,
                    "rating_after": 1050,
                    "rating_change": 50,
                    "base_score": 10.0,
                    "rating_extra_score": 25.0,
                    "score": 35.0,
                },
                {
                    "contest_id": "agc100",
                    "contest_name": "Contest agc100",
                    "series": "agc",
                    "started_at": "2026-12-26T12:00:00Z",
                    "rating_before": None,
                    "rating_after": None,
                    "rating_change": None,
                    "base_score": 15.0,
                    "rating_extra_score": 0.0,
                    "score": 15.0,
                },
            ],
        },
        "daily": [
            {
                "date": "2026-12-21",
                "score": 1.0,
                "luogu_passed_count": 1,
                "atcoder_contest_count": 0,
            },
            {
                "date": "2026-12-24",
                "score": 15.0,
                "luogu_passed_count": 0,
                "atcoder_contest_count": 1,
            },
            {
                "date": "2026-12-25",
                "score": 16.0,
                "luogu_passed_count": 2,
                "atcoder_contest_count": 0,
            },
            {
                "date": "2026-12-26",
                "score": 100.0,
                "luogu_passed_count": 1,
                "atcoder_contest_count": 2,
            },
        ],
    }


def test_recent_activity_rating_change_is_none_without_rating_changes(
    ctx, user_id
):
    db.session.add(
        AtCoderContestParticipation(
            user_id=user_id,
            contest_id="abc200",
            contest_name="Contest abc200",
            contest_series="abc",
            started_at=_to_utc_naive((2026, 12, 27, 10, 0)),
            rating_before=None,
            rating_after=None,
        )
    )
    db.session.commit()

    result = _call(
        user_id, "get_recent_activity_summary", {"days": 1}, now=FIXED_NOW
    )

    assert result["atcoder"]["contest_count"] == 1
    assert result["atcoder"]["rating_change"] is None
    assert result["atcoder"]["contests"][0]["rating_change"] is None
    assert result["atcoder"]["base_score"] == 5.0


def _upcoming_contest(contest_id="abc491"):
    return AtCoderUpcomingContest(
        contest_id=contest_id,
        contest_name="AtCoder Beginner Contest 491",
        series="abc" if contest_id.startswith("abc") else "other",
        starts_at_utc=datetime(2027, 1, 2, 12, 0),
        duration_minutes=100,
        rated_range="- 1999",
        url=f"https://atcoder.jp/contests/{contest_id}",
    )


def test_upcoming_contests_tool_formats_live_results(
    ctx, user_id, monkeypatch
):
    fetched = []

    def fake_fetch():
        fetched.append(True)
        return [_upcoming_contest(), _upcoming_contest("masters2027-qual")]

    monkeypatch.setattr(
        llm_tools.atcoder_crawler,
        "fetch_upcoming_atcoder_contests",
        fake_fetch,
    )

    result = _call(
        user_id,
        "get_upcoming_atcoder_contests",
        "{}",
        now=datetime(2027, 1, 1, 10, 0, tzinfo=SHANGHAI_TZ),
    )

    assert fetched == [True]
    assert result == {
        "source": "https://atcoder.jp/contests/",
        "fetched_at": "2027-01-01T02:00:00+00:00",
        "timezone": "Asia/Shanghai",
        "contests": [
            {
                "contest_id": "abc491",
                "contest_name": "AtCoder Beginner Contest 491",
                "series": "abc",
                "start_time": "2027-01-02T20:00:00+08:00",
                "duration_minutes": 100,
                "rated_range": "- 1999",
                "url": "https://atcoder.jp/contests/abc491",
            },
            {
                "contest_id": "masters2027-qual",
                "contest_name": "AtCoder Beginner Contest 491",
                "series": "other",
                "start_time": "2027-01-02T20:00:00+08:00",
                "duration_minutes": 100,
                "rated_range": "- 1999",
                "url": "https://atcoder.jp/contests/masters2027-qual",
            },
        ],
    }


def test_upcoming_contests_tool_rejects_unknown_arguments_without_fetch(
    ctx, user_id, monkeypatch
):
    def fail_fetch():
        raise AssertionError("should not fetch for invalid arguments")

    monkeypatch.setattr(
        llm_tools.atcoder_crawler,
        "fetch_upcoming_atcoder_contests",
        fail_fetch,
    )

    result = _call(
        user_id,
        "get_upcoming_atcoder_contests",
        {"user_id": 2},
        now=FIXED_NOW,
    )

    assert "未知参数" in result["error"]


def test_upcoming_contests_tool_turns_crawl_error_into_error_result(
    ctx, user_id, monkeypatch
):
    def fail_fetch():
        raise ActivityCrawlError("AtCoder 比赛列表页面返回状态码 500")

    monkeypatch.setattr(
        llm_tools.atcoder_crawler,
        "fetch_upcoming_atcoder_contests",
        fail_fetch,
    )

    result = _call(
        user_id, "get_upcoming_atcoder_contests", "{}", now=FIXED_NOW
    )

    assert result == {"error": "AtCoder 比赛列表页面返回状态码 500"}
