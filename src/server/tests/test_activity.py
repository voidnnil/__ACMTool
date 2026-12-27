from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.extensions import db
from app.models import AtCoderContestParticipation, LuoguPassedProblem, User

PASSWORD = "correct-password"
HEATMAP_URL = "/api/activity/heatmap"
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


@pytest.fixture()
def auth_headers(client, user_id):
    response = client.post("/api/auth/login", json={"password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.get_json()['access_token']}"}


def _add_luogu(app, user_id, records):
    with app.app_context():
        db.session.add_all(
            LuoguPassedProblem(
                user_id=user_id,
                problem_id=problem_id,
                difficulty_key=difficulty_key,
                first_passed_at=first_passed_at,
            )
            for problem_id, difficulty_key, first_passed_at in records
        )
        db.session.commit()


def _add_contests(app, user_id, contests):
    with app.app_context():
        db.session.add_all(
            AtCoderContestParticipation(
                user_id=user_id,
                contest_id=contest_id,
                contest_name=f"Contest {contest_id}",
                contest_series=series,
                started_at=started_at,
                rating_before=rating_before,
                rating_after=rating_after,
            )
            for contest_id, series, started_at, rating_before, rating_after in contests
        )
        db.session.commit()


def _get_heatmap(client, auth_headers, date_from=None, date_to=None):
    params = {}
    if date_from is not None:
        params["from"] = date_from
    if date_to is not None:
        params["to"] = date_to
    return client.get(HEATMAP_URL, query_string=params, headers=auth_headers)


def test_heatmap_requires_valid_token(client, user_id):
    responses = [
        client.get(HEATMAP_URL),
        client.get(HEATMAP_URL, headers={"Authorization": "Bearer invalid-token"}),
    ]
    for response in responses:
        assert response.status_code == 401
        assert response.get_json()["message"]


def test_heatmap_returns_401_when_token_user_deleted(app, client, user_id, auth_headers):
    with app.app_context():
        db.session.delete(db.session.get(User, user_id))
        db.session.commit()

    response = _get_heatmap(client, auth_headers, "2026-01-01", "2026-01-31")

    assert response.status_code == 401
    assert response.get_json()["message"]


@pytest.mark.parametrize(
    "invalid_date",
    [
        "2026-1-1",
        "2026/01/01",
        "20260101",
        "2026-02-30",
        "2026-13-01",
        "2026-00-10",
        "not-a-date",
        "",
        "2026-01-01T00:00:00",
    ],
)
@pytest.mark.parametrize("parameter", ["from", "to"])
def test_heatmap_rejects_invalid_dates(
    client, auth_headers, invalid_date, parameter
):
    params = {"from": "2026-01-01", "to": "2026-12-31"}
    params[parameter] = invalid_date

    response = client.get(HEATMAP_URL, query_string=params, headers=auth_headers)

    assert response.status_code == 400
    assert response.get_json()["message"]


def test_heatmap_rejects_from_after_to(client, auth_headers):
    response = _get_heatmap(client, auth_headers, "2026-03-02", "2026-03-01")

    assert response.status_code == 400
    assert response.get_json()["message"]


def test_heatmap_uses_shanghai_today_and_183_day_default_range(
    client, auth_headers
):
    today_before = datetime.now(SHANGHAI_TZ).date()
    response = _get_heatmap(client, auth_headers)
    today_after = datetime.now(SHANGHAI_TZ).date()

    assert response.status_code == 200
    data = response.get_json()
    assert data["to"] in {today_before.isoformat(), today_after.isoformat()}
    assert data["from"] == (
        date.fromisoformat(data["to"]) - timedelta(days=182)
    ).isoformat()


def test_heatmap_derives_missing_range_endpoint(client, auth_headers):
    today_before = datetime.now(SHANGHAI_TZ).date()
    date_to = today_before - timedelta(days=10)
    only_to = _get_heatmap(client, auth_headers, date_to=date_to.isoformat())
    today_after = datetime.now(SHANGHAI_TZ).date()
    only_from = _get_heatmap(
        client,
        auth_headers,
        date_from=(today_after - timedelta(days=3)).isoformat(),
    )

    assert only_to.status_code == 200
    assert only_to.get_json()["to"] == date_to.isoformat()
    assert only_to.get_json()["from"] == (
        date_to - timedelta(days=182)
    ).isoformat()
    assert only_from.status_code == 200
    assert only_from.get_json()["to"] in {
        today_before.isoformat(),
        today_after.isoformat(),
    }
    assert only_from.get_json()["from"] == (
        date.fromisoformat(only_from.get_json()["to"]) - timedelta(days=3)
    ).isoformat()


def test_heatmap_empty_range_returns_empty_days(client, auth_headers):
    response = _get_heatmap(client, auth_headers, "2026-01-01", "2026-12-31")

    assert response.status_code == 200
    assert response.get_json() == {
        "from": "2026-01-01",
        "to": "2026-12-31",
        "max_score": 0.0,
        "days": [],
    }


def test_heatmap_aggregates_all_difficulty_weights_and_labels(
    app, client, auth_headers, user_id
):
    difficulty_specs = [
        ("unknown", "暂无评定", 1),
        ("red", "红", 1),
        ("orange", "橙", 2),
        ("yellow", "黄", 5),
        ("green", "绿", 8),
        ("cyan", "青", 12),
        ("blue", "蓝", 18),
        ("purple", "紫", 35),
        ("black", "黑", 50),
    ]
    _add_luogu(
        app,
        user_id,
        [
            (f"P-{key}", key, datetime(2026, 3, 15, 4, 0, 0))
            for key, _, _ in difficulty_specs
        ],
    )

    response = _get_heatmap(client, auth_headers, "2026-03-15", "2026-03-15")

    assert response.status_code == 200
    day = response.get_json()["days"][0]
    assert day["date"] == "2026-03-15"
    assert day["luogu"] == {
        "passed_count": 9,
        "score": 132.0,
        "by_difficulty": [
            {
                "key": key,
                "label": label,
                "count": 1,
                "weight": weight,
                "score": float(weight),
            }
            for key, label, weight in difficulty_specs
        ],
    }
    assert day["atcoder"] == {
        "contest_count": 0,
        "base_score": 0.0,
        "rating_extra_score": 0.0,
        "score": 0.0,
        "rating_change": None,
        "contests": [],
    }
    assert day["score"] == 132.0
    assert response.get_json()["max_score"] == 132.0


def test_heatmap_uses_shanghai_business_days_for_luogu_boundaries(
    app, client, auth_headers, user_id
):
    _add_luogu(
        app,
        user_id,
        [
            ("P-first-midnight", "red", datetime(2026, 3, 14, 16, 0, 0)),
            ("P-last-second", "orange", datetime(2026, 3, 15, 15, 59, 59)),
            ("P-next-midnight", "yellow", datetime(2026, 3, 15, 16, 0, 0)),
        ],
    )

    same_day = _get_heatmap(client, auth_headers, "2026-03-15", "2026-03-15")
    two_days = _get_heatmap(client, auth_headers, "2026-03-15", "2026-03-16")

    assert [day["date"] for day in same_day.get_json()["days"]] == ["2026-03-15"]
    assert same_day.get_json()["days"][0]["luogu"]["passed_count"] == 2
    assert same_day.get_json()["days"][0]["luogu"]["score"] == 3.0
    assert two_days.get_json()["days"] == [
        {
            "date": "2026-03-15",
            "score": 3.0,
            "luogu": {
                "passed_count": 2,
                "score": 3.0,
                "by_difficulty": [
                    {
                        "key": "red",
                        "label": "红",
                        "count": 1,
                        "weight": 1,
                        "score": 1.0,
                    },
                    {
                        "key": "orange",
                        "label": "橙",
                        "count": 1,
                        "weight": 2,
                        "score": 2.0,
                    },
                ],
            },
            "atcoder": {
                "contest_count": 0,
                "base_score": 0.0,
                "rating_extra_score": 0.0,
                "score": 0.0,
                "rating_change": None,
                "contests": [],
            },
        },
        {
            "date": "2026-03-16",
            "score": 5.0,
            "luogu": {
                "passed_count": 1,
                "score": 5.0,
                "by_difficulty": [
                    {
                        "key": "yellow",
                        "label": "黄",
                        "count": 1,
                        "weight": 5,
                        "score": 5.0,
                    }
                ],
            },
            "atcoder": {
                "contest_count": 0,
                "base_score": 0.0,
                "rating_extra_score": 0.0,
                "score": 0.0,
                "rating_change": None,
                "contests": [],
            },
        },
    ]
    assert two_days.get_json()["max_score"] == 5.0


def test_heatmap_sums_luogu_records_only_in_requested_range(
    app, client, auth_headers, user_id
):
    _add_luogu(
        app,
        user_id,
        [
            ("P-before", "red", datetime(2026, 2, 28, 15, 59, 59)),
            ("P-in-range", "blue", datetime(2026, 2, 28, 16, 0, 0)),
            ("P-after", "black", datetime(2026, 3, 1, 16, 0, 0)),
        ],
    )

    response = _get_heatmap(client, auth_headers, "2026-03-01", "2026-03-01")

    day = response.get_json()["days"][0]
    assert day["date"] == "2026-03-01"
    assert day["luogu"]["passed_count"] == 1
    assert day["luogu"]["score"] == 18.0


def test_heatmap_atcoder_base_scores_and_unrated_participation(
    app, client, auth_headers, user_id
):
    _add_contests(
        app,
        user_id,
        [
            ("abc001", "abc", datetime(2026, 3, 15, 4, 0, 0), None, None),
            ("arc001", "arc", datetime(2026, 3, 15, 4, 30, 0), None, None),
            ("agc001", "agc", datetime(2026, 3, 15, 5, 0, 0), None, None),
        ],
    )

    response = _get_heatmap(client, auth_headers, "2026-03-15", "2026-03-15")

    atcoder = response.get_json()["days"][0]["atcoder"]
    assert atcoder["contest_count"] == 3
    assert atcoder["base_score"] == 30.0
    assert atcoder["rating_extra_score"] == 0.0
    assert atcoder["score"] == 30.0
    assert atcoder["rating_change"] is None
    assert [
        (contest["series"], contest["base_score"], contest["score"])
        for contest in atcoder["contests"]
    ] == [
        ("abc", 5.0, 5.0),
        ("arc", 10.0, 10.0),
        ("agc", 15.0, 15.0),
    ]


def test_heatmap_rating_extra_score_boundary_at_800(
    app, client, auth_headers, user_id
):
    _add_contests(
        app,
        user_id,
        [
            ("abc-below", "abc", datetime(2026, 3, 15, 4, 0, 0), 799, 801),
            ("abc-equal", "abc", datetime(2026, 3, 15, 4, 10, 0), 800, 850),
            ("abc-above", "abc", datetime(2026, 3, 15, 4, 20, 0), 801, 802),
        ],
    )

    response = _get_heatmap(client, auth_headers, "2026-03-15", "2026-03-15")

    atcoder = response.get_json()["days"][0]["atcoder"]
    contests = {contest["contest_id"]: contest for contest in atcoder["contests"]}
    assert contests["abc-below"]["rating_extra_score"] == 0.2
    assert contests["abc-below"]["score"] == 5.2
    assert contests["abc-equal"]["rating_extra_score"] == 25.0
    assert contests["abc-equal"]["score"] == 30.0
    assert contests["abc-above"]["rating_extra_score"] == 0.5
    assert contests["abc-above"]["score"] == 5.5
    assert atcoder["base_score"] == 15.0
    assert atcoder["rating_extra_score"] == 25.7
    assert atcoder["score"] == 40.7
    assert atcoder["rating_change"] == 2 + 50 + 1


def test_heatmap_handles_positive_negative_and_missing_rating(
    app, client, auth_headers, user_id
):
    _add_contests(
        app,
        user_id,
        [
            ("abc-positive", "abc", datetime(2026, 3, 15, 4, 0, 0), 1000, 1100),
            ("arc-negative", "arc", datetime(2026, 3, 15, 4, 10, 0), 1000, 900),
            ("agc-unrated", "agc", datetime(2026, 3, 15, 4, 20, 0), None, None),
            ("abc-other-day", "abc", datetime(2026, 3, 16, 4, 0, 0), None, None),
        ],
    )

    response = _get_heatmap(client, auth_headers, "2026-03-15", "2026-03-16")

    first_day, second_day = response.get_json()["days"]
    atcoder = first_day["atcoder"]
    contests = {contest["contest_id"]: contest for contest in atcoder["contests"]}
    assert contests["abc-positive"]["rating_change"] == 100
    assert contests["abc-positive"]["rating_extra_score"] == 50.0
    assert contests["abc-positive"]["score"] == 55.0
    assert contests["arc-negative"]["rating_change"] == -100
    assert contests["arc-negative"]["rating_extra_score"] == 0.0
    assert contests["arc-negative"]["score"] == 10.0
    assert contests["agc-unrated"]["rating_change"] is None
    assert contests["agc-unrated"]["rating_extra_score"] == 0.0
    assert contests["agc-unrated"]["score"] == 15.0
    assert atcoder["contest_count"] == 3
    assert atcoder["base_score"] == 30.0
    assert atcoder["rating_extra_score"] == 50.0
    assert atcoder["score"] == 80.0
    assert atcoder["rating_change"] == 0
    assert second_day["atcoder"]["contest_count"] == 1
    assert second_day["atcoder"]["rating_change"] is None
    assert second_day["atcoder"]["base_score"] == 5.0


def test_heatmap_attributes_atcoder_contests_to_shanghai_start_day(
    app, client, auth_headers, user_id
):
    _add_contests(
        app,
        user_id,
        [
            ("abc-midnight", "abc", datetime(2026, 3, 14, 16, 0, 0), None, None),
            ("arc-late", "arc", datetime(2026, 3, 15, 15, 30, 0), None, None),
            ("agc-next-midnight", "agc", datetime(2026, 3, 15, 16, 0, 0), None, None),
        ],
    )

    response = _get_heatmap(client, auth_headers, "2026-03-15", "2026-03-16")
    days = response.get_json()["days"]

    assert [day["date"] for day in days] == ["2026-03-15", "2026-03-16"]
    assert [day["atcoder"]["contest_count"] for day in days] == [2, 1]
    assert [
        contest["contest_id"] for contest in days[0]["atcoder"]["contests"]
    ] == ["abc-midnight", "arc-late"]
    assert days[1]["atcoder"]["contests"][0]["contest_id"] == "agc-next-midnight"


def test_heatmap_formats_contests_and_sorts_them(
    app, client, auth_headers, user_id
):
    _add_contests(
        app,
        user_id,
        [
            ("arc-later", "arc", datetime(2026, 3, 15, 12, 0, 0), 900, 950),
            ("abc-tie", "abc", datetime(2026, 3, 15, 13, 0, 0), None, None),
            ("arc-tie", "arc", datetime(2026, 3, 15, 13, 0, 0), None, None),
        ],
    )

    response = _get_heatmap(client, auth_headers, "2026-03-15", "2026-03-15")

    contests = response.get_json()["days"][0]["atcoder"]["contests"]
    assert [contest["contest_id"] for contest in contests] == [
        "arc-later",
        "abc-tie",
        "arc-tie",
    ]
    assert contests[0]["started_at"] == "2026-03-15T12:00:00Z"
    assert contests[0]["rating_before"] == 900
    assert contests[0]["rating_after"] == 950
    assert contests[0]["rating_change"] == 50
    assert contests[0]["contest_name"] == "Contest arc-later"
    assert set(contests[0]) == {
        "contest_id",
        "contest_name",
        "series",
        "started_at",
        "rating_before",
        "rating_after",
        "rating_change",
        "base_score",
        "rating_extra_score",
        "score",
    }


def test_heatmap_returns_sparse_days_in_ascending_order_and_max_score(
    app, client, auth_headers, user_id
):
    _add_luogu(
        app,
        user_id,
        [
            ("P-1", "red", datetime(2026, 3, 2, 4, 0, 0)),
            ("P-2", "black", datetime(2026, 3, 20, 4, 0, 0)),
            ("P-3", "black", datetime(2026, 3, 22, 4, 0, 0)),
        ],
    )

    response = _get_heatmap(client, auth_headers, "2026-03-01", "2026-03-31")
    data = response.get_json()

    assert [day["date"] for day in data["days"]] == [
        "2026-03-02",
        "2026-03-20",
        "2026-03-22",
    ]
    assert [day["score"] for day in data["days"]] == [1.0, 50.0, 50.0]
    assert data["max_score"] == 50.0


def test_heatmap_only_counts_current_user(
    app, client, user_id, auth_headers
):
    with app.app_context():
        other_user = User(username="other-user")
        other_user.set_password(PASSWORD)
        db.session.add(other_user)
        db.session.commit()
        other_user_id = other_user.id
    _add_luogu(
        app,
        user_id,
        [("P-mine", "red", datetime(2026, 3, 15, 4, 0, 0))],
    )
    _add_luogu(
        app,
        other_user_id,
        [("P-other", "black", datetime(2026, 3, 15, 4, 0, 0))],
    )
    _add_contests(
        app,
        other_user_id,
        [("abc-other", "abc", datetime(2026, 3, 15, 4, 0, 0), 1000, 1100)],
    )

    response = _get_heatmap(client, auth_headers, "2026-03-15", "2026-03-15")
    data = response.get_json()

    assert data["days"][0]["luogu"]["passed_count"] == 1
    assert data["days"][0]["luogu"]["score"] == 1.0
    assert data["days"][0]["atcoder"]["contest_count"] == 0
    assert data["max_score"] == 1.0


def test_heatmap_score_is_luogu_plus_atcoder_and_by_difficulty_only_counts(
    app, client, auth_headers, user_id
):
    _add_luogu(
        app,
        user_id,
        [
            ("P-1", "red", datetime(2026, 3, 15, 4, 0, 0)),
            ("P-2", "red", datetime(2026, 3, 15, 4, 1, 0)),
            ("P-3", "blue", datetime(2026, 3, 15, 4, 2, 0)),
        ],
    )
    _add_contests(
        app,
        user_id,
        [("arc-1", "arc", datetime(2026, 3, 15, 12, 0, 0), 900, 950)],
    )

    response = _get_heatmap(client, auth_headers, "2026-03-15", "2026-03-15")
    day = response.get_json()["days"][0]

    assert day["luogu"]["passed_count"] == 3
    assert day["luogu"]["score"] == 20.0
    assert [item["key"] for item in day["luogu"]["by_difficulty"]] == [
        "red",
        "blue",
    ]
    assert day["luogu"]["by_difficulty"][0] == {
        "key": "red",
        "label": "红",
        "count": 2,
        "weight": 1,
        "score": 2.0,
    }
    assert day["atcoder"]["score"] == 35.0
    assert day["atcoder"]["rating_change"] == 50
    assert day["score"] == 55.0
