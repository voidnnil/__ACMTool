from __future__ import annotations

import requests
from tests.support.harness import TEST_PASSWORD


PROTECTED_ENDPOINTS = (
    ("GET", "/api/activity/heatmap"),
    ("GET", "/api/activity/accounts"),
    ("PATCH", "/api/activity/accounts"),
    ("GET", "/api/activity/colors"),
    ("PATCH", "/api/activity/colors"),
    ("GET", "/api/important-dates"),
    ("POST", "/api/important-dates"),
    ("PATCH", "/api/important-dates/1"),
    ("DELETE", "/api/important-dates/1"),
    ("GET", "/api/llm/settings"),
    ("PATCH", "/api/llm/settings"),
    ("POST", "/api/llm/chat"),
)


def test_auth_and_protected_endpoint_boundaries(live_server):
    base_url = live_server.base_url
    for method, path in PROTECTED_ENDPOINTS:
        response = requests.request(
            method,
            f"{base_url}{path}",
            json={},
            timeout=20,
        )
        assert response.status_code == 401, (method, path, response.text)

    invalid_token = requests.get(
        f"{base_url}/api/activity/heatmap",
        headers={"Authorization": "Bearer invalid-token"},
        timeout=20,
    )
    assert invalid_token.status_code == 401

    wrong_password = requests.post(
        f"{base_url}/api/auth/login",
        json={"password": "wrong-password"},
        timeout=20,
    )
    assert wrong_password.status_code == 401
    assert wrong_password.json()["message"] == "密码错误"

    empty_password = requests.post(
        f"{base_url}/api/auth/login",
        json={"password": "   "},
        timeout=20,
    )
    assert empty_password.status_code == 400

    not_json = requests.post(
        f"{base_url}/api/auth/login",
        data="password=wrong",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=20,
    )
    assert not_json.status_code == 400

    login = requests.post(
        f"{base_url}/api/auth/login",
        json={"password": TEST_PASSWORD},
        timeout=20,
    )
    assert login.status_code == 200
    assert login.json()["access_token"]


def test_account_and_important_date_boundaries(api):
    invalid_accounts = (
        [],
        {},
        {"luogu_uid": "abc"},
        {"luogu_uid": 12345},
        {"luogu_uid": "1" * 33},
        {"atcoder_handle": "bad handle"},
        {"atcoder_handle": "a" * 65},
    )
    for payload in invalid_accounts:
        response = api.patch("/api/activity/accounts", json=payload)
        assert response.status_code == 400, (payload, response.text)

    invalid_dates = (
        "2099-2-1",
        "2099-02-30",
        "not-a-date",
        "",
        None,
        123,
    )
    for date_value in invalid_dates:
        response = api.post(
            "/api/important-dates",
            json={"date": date_value, "name": "Boundary date"},
        )
        assert response.status_code == 400, (date_value, response.text)

    missing_payloads = (
        {},
        {"date": "2099-02-01"},
        {"name": "Missing date"},
        [],
        "not-an-object",
    )
    for payload in missing_payloads:
        response = api.post("/api/important-dates", json=payload)
        assert response.status_code == 400, (payload, response.text)

    for name, expected_status in (
        ("", 400),
        ("   ", 400),
        ("A", 201),
        ("A" * 120, 201),
        ("A" * 121, 400),
        (None, 400),
    ):
        response = api.post(
            "/api/important-dates",
            json={"date": "2099-02-01", "name": name},
        )
        assert response.status_code == expected_status, (name, response.text)

    invalid_type_name = api.post(
        "/api/important-dates",
        json={"date": "2099-02-01", "name": 123},
    )
    assert invalid_type_name.status_code == 400

    missing_update = api.patch(
        "/api/important-dates/999999",
        json={"name": "Missing"},
    )
    assert missing_update.status_code == 404
    missing_delete = api.delete("/api/important-dates/999999")
    assert missing_delete.status_code == 404

    # Valid upper-bound account values are accepted. This clears activity data,
    # so it is intentionally the last operation in this test.
    valid_accounts = api.patch(
        "/api/activity/accounts",
        json={"luogu_uid": "1" * 32, "atcoder_handle": "a" * 64},
    )
    assert valid_accounts.status_code == 200


def test_heatmap_date_range_and_color_boundaries(api):
    bad_ranges = (
        {"from": "2026-02-30", "to": "2026-03-01"},
        {"from": "2026-2-3", "to": "2026-02-04"},
        {"from": "2026-02-04", "to": "2026-02-03"},
        {"from": "not-a-date", "to": "2026-02-03"},
    )
    for params in bad_ranges:
        response = api.get("/api/activity/heatmap", params=params)
        assert response.status_code == 400, (params, response.text)

    single_day = api.get(
        "/api/activity/heatmap",
        params={"from": "2026-02-04", "to": "2026-02-04"},
    )
    assert single_day.status_code == 200
    assert single_day.json()["from"] == "2026-02-04"
    assert single_day.json()["to"] == "2026-02-04"

    leap_day = api.get(
        "/api/activity/heatmap",
        params={"from": "2028-02-29", "to": "2028-02-29"},
    )
    assert leap_day.status_code == 200
    assert leap_day.json()["from"] == "2028-02-29"
    assert leap_day.json()["to"] == "2028-02-29"

    invalid_color_payloads = (
        {},
        {"low_color": "#aabbcc"},
        {"high_color": "#aabbcc"},
        {"low_color": None, "high_color": "#aabbcc"},
        {"low_color": "#aabbcc", "high_color": None},
        {"low_color": "#12345", "high_color": "#aabbcc"},
        {"low_color": "#abcdeg", "high_color": "#aabbcc"},
        {"low_color": 123, "high_color": "#aabbcc"},
        [],
    )
    for payload in invalid_color_payloads:
        response = api.patch("/api/activity/colors", json=payload)
        assert response.status_code == 400, (payload, response.text)

    reset = api.patch(
        "/api/activity/colors",
        json={"low_color": None, "high_color": None},
    )
    assert reset.status_code == 200
    assert reset.json() == {"low_color": None, "high_color": None}
    assert api.get("/api/activity/colors").json() == {
        "low_color": None,
        "high_color": None,
    }
