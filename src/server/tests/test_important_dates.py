from datetime import date

import pytest
from flask_jwt_extended import create_access_token

from app.extensions import db
from app.models import ImportantDate, User

PASSWORD = "correct-password"
URL = "/api/important-dates"
HEATMAP_URL = "/api/activity/heatmap"


@pytest.fixture()
def auth_headers(client, user_id):
    response = client.post("/api/auth/login", json={"password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.get_json()['access_token']}"}


def _create_important_date(client, headers, date_value, name):
    return client.post(
        URL,
        json={"date": date_value, "name": name},
        headers=headers,
    )


def _headers_for_new_user(app, username):
    with app.app_context():
        user = User(username=username)
        user.set_password(PASSWORD)
        db.session.add(user)
        db.session.commit()
        token = create_access_token(identity=str(user.id))
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", URL),
        ("post", URL),
        ("patch", f"{URL}/1"),
        ("delete", f"{URL}/1"),
    ],
)
def test_important_dates_endpoints_require_jwt(client, method, path):
    responses = [
        getattr(client, method)(path),
        getattr(client, method)(
            path, headers={"Authorization": "Bearer invalid-token"}
        ),
    ]
    for response in responses:
        assert response.status_code == 401
        assert response.get_json()["message"]


def test_list_starts_empty(client, auth_headers):
    response = client.get(URL, headers=auth_headers)

    assert response.status_code == 200
    assert response.get_json() == {"important_dates": []}


def test_create_allows_multiple_same_day_records_with_trimmed_names(
    app, client, auth_headers, user_id
):
    first = _create_important_date(client, auth_headers, "2026-03-10", "  期中考试  ")
    second = _create_important_date(client, auth_headers, "2026-03-10", "模拟赛")
    third = _create_important_date(client, auth_headers, "2026-03-01", "ABC")
    duplicate = _create_important_date(
        client, auth_headers, "2026-03-10", "期中考试"
    )

    for response in (first, second, third, duplicate):
        assert response.status_code == 201
        assert set(response.get_json()) == {"id", "date", "name"}

    first_data = first.get_json()
    second_data = second.get_json()
    third_data = third.get_json()
    duplicate_data = duplicate.get_json()
    assert first_data["date"] == "2026-03-10"
    assert first_data["name"] == "期中考试"
    assert second_data["date"] == "2026-03-10"
    assert duplicate_data == {
        "id": duplicate_data["id"],
        "date": "2026-03-10",
        "name": "期中考试",
    }
    assert len(
        {item["id"] for item in (first_data, second_data, third_data, duplicate_data)}
    ) == 4

    response = client.get(URL, headers=auth_headers)

    assert response.status_code == 200
    assert response.get_json() == {
        "important_dates": [
            {"id": third_data["id"], "date": "2026-03-01", "name": "ABC"},
            {"id": first_data["id"], "date": "2026-03-10", "name": "期中考试"},
            {"id": second_data["id"], "date": "2026-03-10", "name": "模拟赛"},
            {
                "id": duplicate_data["id"],
                "date": "2026-03-10",
                "name": "期中考试",
            },
        ]
    }

    with app.app_context():
        stored = db.session.get(ImportantDate, first_data["id"])
        assert stored.user_id == user_id
        assert stored.date == date(2026, 3, 10)
        assert isinstance(stored.date, date)
        assert stored.name == "期中考试"


def test_create_accepts_name_at_trimmed_max_length(client, auth_headers):
    max_name = "a" * 120

    response = _create_important_date(
        client, auth_headers, "2026-05-01", f"  {max_name}  "
    )

    assert response.status_code == 201
    assert response.get_json()["name"] == max_name


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"date": "2026-01-01"},
        {"name": "事项"},
        {"date": "2026-1-1", "name": "事项"},
        {"date": "2026/01/01", "name": "事项"},
        {"date": "20260101", "name": "事项"},
        {"date": "2026-02-30", "name": "事项"},
        {"date": "2026-13-01", "name": "事项"},
        {"date": "2026-01-01T00:00:00", "name": "事项"},
        {"date": "", "name": "事项"},
        {"date": None, "name": "事项"},
        {"date": 20260101, "name": "事项"},
        {"date": ["2026-01-01"], "name": "事项"},
        {"date": {"year": 2026}, "name": "事项"},
        {"date": "2026-01-01", "name": None},
        {"date": "2026-01-01", "name": 123},
        {"date": "2026-01-01", "name": ""},
        {"date": "2026-01-01", "name": "   "},
        {"date": "2026-01-01", "name": "a" * 121},
        {"date": "2026-01-01", "name": ["事项"]},
    ],
)
def test_create_rejects_invalid_fields(client, auth_headers, payload):
    response = client.post(URL, json=payload, headers=auth_headers)

    assert response.status_code == 400
    assert response.get_json()["message"]


def test_create_rejects_missing_or_non_object_json(client, auth_headers):
    responses = [
        client.post(URL, headers=auth_headers),
        client.post(URL, headers=auth_headers, json=[]),
        client.post(URL, headers=auth_headers, json=["2026-01-01", "事项"]),
        client.post(URL, headers=auth_headers, json="事项"),
        client.post(URL, headers=auth_headers, json=123),
        client.post(
            URL, headers=auth_headers, data="{", content_type="application/json"
        ),
        client.post(
            URL, headers=auth_headers, data="null", content_type="application/json"
        ),
    ]

    for response in responses:
        assert response.status_code == 400
        assert response.get_json()["message"]


def test_patch_updates_name_date_and_returns_full_record(
    app, client, auth_headers, user_id
):
    created = _create_important_date(client, auth_headers, "2026-03-10", "期中考试")
    assert created.status_code == 201
    record = created.get_json()
    url = f"{URL}/{record['id']}"

    response = client.patch(
        url, headers=auth_headers, json={"name": "  新名称  ", "unknown": "ignored"}
    )
    assert response.status_code == 200
    assert response.get_json() == {
        "id": record["id"],
        "date": "2026-03-10",
        "name": "新名称",
    }

    response = client.patch(url, headers=auth_headers, json={"date": "2026-04-01"})
    assert response.status_code == 200
    assert response.get_json() == {
        "id": record["id"],
        "date": "2026-04-01",
        "name": "新名称",
    }

    response = client.patch(
        url, headers=auth_headers, json={"date": "2026-04-02", "name": " 最终 "}
    )
    assert response.status_code == 200
    assert response.get_json() == {
        "id": record["id"],
        "date": "2026-04-02",
        "name": "最终",
    }

    listed = client.get(URL, headers=auth_headers).get_json()["important_dates"]
    assert listed == [
        {"id": record["id"], "date": "2026-04-02", "name": "最终"}
    ]
    with app.app_context():
        stored = db.session.get(ImportantDate, record["id"])
        assert stored.user_id == user_id
        assert stored.date == date(2026, 4, 2)
        assert stored.name == "最终"


@pytest.mark.parametrize("payload", [{}, {"unknown": "x"}, {"date2": "2026-01-01"}])
def test_patch_requires_at_least_one_known_field(
    client, auth_headers, payload
):
    created = _create_important_date(client, auth_headers, "2026-03-10", "期中考试")
    record = created.get_json()

    response = client.patch(
        f"{URL}/{record['id']}", headers=auth_headers, json=payload
    )

    assert response.status_code == 400
    assert response.get_json()["message"]
    listed = client.get(URL, headers=auth_headers).get_json()["important_dates"]
    assert listed == [record]


@pytest.mark.parametrize(
    "payload",
    [
        {"date": "2026-1-1"},
        {"date": "2026-02-30"},
        {"date": "2026-01-01T00:00:00"},
        {"date": None},
        {"date": 20260401},
        {"date": ["2026-04-01"]},
        {"name": None},
        {"name": ""},
        {"name": "   "},
        {"name": 123},
        {"name": ["新名称"]},
        {"name": "a" * 121},
        {"date": "2026-04-01", "name": ""},
        {"date": "bad-date", "name": "新名称"},
    ],
)
def test_patch_rejects_invalid_fields_and_keeps_record_unchanged(
    client, auth_headers, payload
):
    created = _create_important_date(client, auth_headers, "2026-03-10", "期中考试")
    record = created.get_json()

    response = client.patch(
        f"{URL}/{record['id']}", headers=auth_headers, json=payload
    )

    assert response.status_code == 400
    assert response.get_json()["message"]
    listed = client.get(URL, headers=auth_headers).get_json()["important_dates"]
    assert listed == [record]


def test_patch_rejects_non_object_or_malformed_json(client, auth_headers):
    created = _create_important_date(client, auth_headers, "2026-03-10", "期中考试")
    record = created.get_json()
    url = f"{URL}/{record['id']}"
    responses = [
        client.patch(url, headers=auth_headers),
        client.patch(url, headers=auth_headers, json=[]),
        client.patch(url, headers=auth_headers, json="name"),
        client.patch(url, headers=auth_headers, json=123),
        client.patch(
            url, headers=auth_headers, data="{", content_type="application/json"
        ),
        client.patch(
            url, headers=auth_headers, data="null", content_type="application/json"
        ),
    ]

    for response in responses:
        assert response.status_code == 400
        assert response.get_json()["message"]

    listed = client.get(URL, headers=auth_headers).get_json()["important_dates"]
    assert listed == [record]


def test_patch_missing_record_returns_404(client, auth_headers):
    response = client.patch(
        f"{URL}/999999", headers=auth_headers, json={"name": "新名称"}
    )

    assert response.status_code == 404
    assert response.get_json()["message"]


def test_patch_other_users_record_returns_404_and_keeps_it(
    app, client, auth_headers
):
    other_headers = _headers_for_new_user(app, "other-user")
    created = _create_important_date(
        client, other_headers, "2026-05-05", "他人的事项"
    )
    record = created.get_json()

    response = client.patch(
        f"{URL}/{record['id']}", headers=auth_headers, json={"name": "被修改"}
    )

    assert response.status_code == 404
    assert response.get_json()["message"]
    assert client.get(URL, headers=auth_headers).get_json() == {
        "important_dates": []
    }
    assert client.get(URL, headers=other_headers).get_json() == {
        "important_dates": [record]
    }


def test_delete_returns_empty_204_and_removes_record(
    app, client, auth_headers
):
    created = _create_important_date(client, auth_headers, "2026-03-10", "期中考试")
    record = created.get_json()

    response = client.delete(f"{URL}/{record['id']}", headers=auth_headers)

    assert response.status_code == 204
    assert response.data == b""
    assert client.get(URL, headers=auth_headers).get_json() == {
        "important_dates": []
    }
    with app.app_context():
        assert db.session.get(ImportantDate, record["id"]) is None

    missing = client.delete(f"{URL}/{record['id']}", headers=auth_headers)
    assert missing.status_code == 404
    assert missing.get_json()["message"]


def test_delete_other_users_record_returns_404_and_keeps_it(
    app, client, auth_headers
):
    other_headers = _headers_for_new_user(app, "other-user")
    created = _create_important_date(
        client, other_headers, "2026-05-05", "他人的事项"
    )
    record = created.get_json()

    response = client.delete(f"{URL}/{record['id']}", headers=auth_headers)

    assert response.status_code == 404
    assert response.get_json()["message"]
    assert client.get(URL, headers=auth_headers).get_json() == {
        "important_dates": []
    }
    assert client.get(URL, headers=other_headers).get_json() == {
        "important_dates": [record]
    }


def test_list_data_is_isolated_by_user(app, client, auth_headers):
    mine = _create_important_date(client, auth_headers, "2026-06-01", "我的事项")
    assert mine.status_code == 201
    other_headers = _headers_for_new_user(app, "other-user")
    theirs = _create_important_date(
        client, other_headers, "2026-06-02", "他人的事项"
    )
    assert theirs.status_code == 201

    assert client.get(URL, headers=auth_headers).get_json() == {
        "important_dates": [mine.get_json()]
    }
    assert client.get(URL, headers=other_headers).get_json() == {
        "important_dates": [theirs.get_json()]
    }


def test_important_dates_are_not_included_in_heatmap(client, auth_headers):
    created = _create_important_date(client, auth_headers, "2026-03-15", "期中考试")
    assert created.status_code == 201

    response = client.get(
        HEATMAP_URL,
        query_string={"from": "2026-03-01", "to": "2026-03-31"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "from": "2026-03-01",
        "to": "2026-03-31",
        "max_score": 0.0,
        "days": [],
    }
