from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def test_user_journey_heatmap_colors_important_dates_and_accounts(api):
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    date_from = today - timedelta(days=6)

    heatmap = api.get(
        "/api/activity/heatmap",
        params={"from": date_from.isoformat(), "to": today.isoformat()},
    )
    assert heatmap.status_code == 200
    payload = heatmap.json()
    assert payload["from"] == date_from.isoformat()
    assert payload["to"] == today.isoformat()
    active_days = [day for day in payload["days"] if day["score"] > 0]
    assert active_days
    assert all(
        date_from.isoformat() <= day["date"] <= today.isoformat()
        for day in payload["days"]
    )
    assert any(day["luogu"]["passed_count"] > 0 for day in active_days)
    assert any(day["atcoder"]["contest_count"] > 0 for day in active_days)

    colors = api.patch(
        "/api/activity/colors",
        json={"low_color": "#aabbcc", "high_color": "#ddeeff"},
    )
    assert colors.status_code == 200
    assert colors.json() == {"low_color": "#aabbcc", "high_color": "#ddeeff"}
    assert api.get("/api/activity/colors").json() == colors.json()

    created = api.post(
        "/api/important-dates",
        json={"date": "2099-01-02", "name": "Final review"},
    )
    assert created.status_code == 201
    record = created.json()
    assert set(record) == {"id", "date", "name"}

    listed = api.get("/api/important-dates")
    assert listed.status_code == 200
    assert listed.json()["important_dates"] == [record]

    updated = api.patch(
        f"/api/important-dates/{record['id']}",
        json={"date": "2099-01-03", "name": "Final review updated"},
    )
    assert updated.status_code == 200
    assert updated.json() == {
        "id": record["id"],
        "date": "2099-01-03",
        "name": "Final review updated",
    }

    deleted = api.delete(f"/api/important-dates/{record['id']}")
    assert deleted.status_code == 204
    assert api.get("/api/important-dates").json() == {"important_dates": []}

    # Changing accounts clears that user's activity data, so configure them last.
    accounts = api.patch(
        "/api/activity/accounts",
        json={"luogu_uid": "12345", "atcoder_handle": "acmtool_tester"},
    )
    assert accounts.status_code == 200
    assert accounts.json() == {
        "luogu_uid": "12345",
        "atcoder_handle": "acmtool_tester",
    }
    assert api.get("/api/activity/accounts").json() == accounts.json()


def test_llm_api_key_and_chat_acceptance(api, fake_upstreams):
    settings = api.get("/api/llm/settings")
    assert settings.status_code == 200
    assert settings.json() == {"has_api_key": False, "model": "deepseek-flash"}

    key = "sk-acceptance-test-key"
    saved = api.patch("/api/llm/settings", json={"api_key": f"  {key}  "})
    assert saved.status_code == 200
    assert saved.json()["has_api_key"] is True
    assert key not in saved.text

    fake_upstreams.queue_chat_message("已收到，**Markdown** 内容稍后在页面展示。")
    response = api.post(
        "/api/llm/chat",
        json={"messages": [{"role": "user", "content": "帮我看看近期情况"}]},
    )
    assert response.status_code == 200
    assert response.json()["reply"] == "已收到，**Markdown** 内容稍后在页面展示。"
    assert key not in response.text
    assert len(fake_upstreams.chat_requests) == 1

    cleared = api.patch("/api/llm/settings", json={"api_key": None})
    assert cleared.status_code == 200
    assert cleared.json()["has_api_key"] is False
