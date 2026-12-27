from __future__ import annotations

import json
from typing import Any

from tests.support.fake_upstreams import FakeUpstreams

DUMMY_KEY = "sk-fake-model-test-key"
TOOL_NAMES = {
    "list_important_dates",
    "add_important_date",
    "delete_important_date",
    "get_recent_activity_summary",
    "get_upcoming_atcoder_contests",
}


def _configure_key(api) -> None:
    response = api.patch("/api/llm/settings", json={"api_key": DUMMY_KEY})
    assert response.status_code == 200
    assert response.json()["has_api_key"] is True


def _tool_call(
    call_id: str,
    name: str,
    arguments: str | dict[str, Any],
) -> dict[str, Any]:
    raw_arguments = (
        arguments if isinstance(arguments, str) else json.dumps(arguments)
    )
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": raw_arguments},
    }


def _chat(api, content: str = "请调用工具"):
    return api.post(
        "/api/llm/chat",
        json={"messages": [{"role": "user", "content": content}]},
    )


def _tool_messages(request: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        message
        for message in request["json"]["messages"]
        if message["role"] == "tool"
    ]


def test_chat_request_contract_and_plain_reply(api, fake_upstreams: FakeUpstreams):
    _configure_key(api)
    fake_upstreams.queue_chat_message("普通回复")

    response = _chat(api, "你好")
    assert response.status_code == 200
    assert response.json()["reply"] == "普通回复"
    assert DUMMY_KEY not in response.text
    assert len(fake_upstreams.chat_requests) == 1

    request = fake_upstreams.chat_requests[0]
    assert request["path"] == "/chat/completions"
    assert request["headers"]["authorization"] == f"Bearer {DUMMY_KEY}"
    payload = request["json"]
    assert payload["model"] == "deepseek-flash"
    assert payload["thinking"] == {"type": "disabled"}
    assert payload["tool_choice"] == "auto"
    assert payload["stream"] is False
    assert {tool["function"]["name"] for tool in payload["tools"]} == TOOL_NAMES
    assert payload["messages"][0]["role"] == "system"
    assert "当前用户：acceptance-test-user" in payload["messages"][0]["content"]
    assert payload["messages"][-1] == {"role": "user", "content": "你好"}


def test_multiple_tool_calls_add_important_dates(api, fake_upstreams: FakeUpstreams):
    _configure_key(api)
    tool_calls = [
        _tool_call(
            "call-add-1",
            "add_important_date",
            {"date": "2099-03-01", "name": "First boundary date"},
        ),
        _tool_call(
            "call-add-2",
            "add_important_date",
            {"date": "2099-03-02", "name": "Second boundary date"},
        ),
    ]
    fake_upstreams.queue_chat_tool_calls(tool_calls)
    fake_upstreams.queue_chat_message("已添加两条重要日期")

    response = _chat(api)
    assert response.status_code == 200
    assert response.json()["reply"] == "已添加两条重要日期"
    assert response.json()["actions"] == [
        {"name": "add_important_date", "ok": True, "error": None},
        {"name": "add_important_date", "ok": True, "error": None},
    ]

    listed = api.get("/api/important-dates").json()["important_dates"]
    assert [item["date"] for item in listed] == ["2099-03-01", "2099-03-02"]
    assert {item["name"] for item in listed} == {
        "First boundary date",
        "Second boundary date",
    }

    assert len(fake_upstreams.chat_requests) == 2
    second_messages = fake_upstreams.chat_requests[1]["json"]["messages"]
    assistant_tool_message = next(
        message
        for message in second_messages
        if message["role"] == "assistant" and message.get("tool_calls")
    )
    assert len(assistant_tool_message["tool_calls"]) == 2
    tool_messages = _tool_messages(fake_upstreams.chat_requests[1])
    assert [message["tool_call_id"] for message in tool_messages] == [
        "call-add-1",
        "call-add-2",
    ]
    assert all("error" not in json.loads(message["content"]) for message in tool_messages)


def test_delete_important_date_tool(api, fake_upstreams: FakeUpstreams):
    created = api.post(
        "/api/important-dates",
        json={"date": "2099-04-01", "name": "To be deleted"},
    )
    assert created.status_code == 201
    record_id = created.json()["id"]

    _configure_key(api)
    fake_upstreams.queue_chat_tool_calls(
        [_tool_call("call-delete", "delete_important_date", {"id": record_id})]
    )
    fake_upstreams.queue_chat_message("已删除该重要日期")

    response = _chat(api)
    assert response.status_code == 200
    assert response.json()["actions"] == [
        {"name": "delete_important_date", "ok": True, "error": None}
    ]
    assert api.get("/api/important-dates").json()["important_dates"] == []


def test_upcoming_atcoder_contests_tool_uses_fake_page(
    api, fake_upstreams: FakeUpstreams
):
    _configure_key(api)
    fake_upstreams.queue_chat_tool_calls(
        [_tool_call("call-upcoming", "get_upcoming_atcoder_contests", {})]
    )
    fake_upstreams.queue_chat_message("查询完成")

    response = _chat(api)
    assert response.status_code == 200
    assert response.json()["actions"] == [
        {"name": "get_upcoming_atcoder_contests", "ok": True, "error": None}
    ]
    assert len(fake_upstreams.atcoder_requests) == 1

    tool_message = _tool_messages(fake_upstreams.chat_requests[1])[0]
    result = json.loads(tool_message["content"])
    assert result["source"] == "https://atcoder.jp/contests/"
    upcoming = result["contests"]
    assert [contest["contest_id"] for contest in upcoming] == ["abc999", "arc999"]
    first = upcoming[0]
    assert first["contest_name"] == "Fake AtCoder Beginner Contest 999"
    assert first["series"] == "abc"
    assert first["start_time"] == "2099-01-02T20:00:00+08:00"
    assert first["duration_minutes"] == 100
    assert first["rated_range"] == "- 1999"
    assert first["url"] == "https://atcoder.jp/contests/abc999"


def test_recent_activity_summary_tool(api, fake_upstreams: FakeUpstreams):
    _configure_key(api)
    for days in (7, 366):
        fake_upstreams.queue_chat_tool_calls(
            [
                _tool_call(
                    f"call-summary-{days}",
                    "get_recent_activity_summary",
                    {"days": days},
                )
            ]
        )
        fake_upstreams.queue_chat_message("汇总完成")

        response = _chat(api)
        assert response.status_code == 200
        assert response.json()["actions"] == [
            {"name": "get_recent_activity_summary", "ok": True, "error": None}
        ]

        tool_message = _tool_messages(fake_upstreams.chat_requests[-1])[0]
        summary = json.loads(tool_message["content"])
        assert summary["days"] == days
        assert summary["active_days_count"] >= 1
        assert summary["total_score"] > 0
        assert summary["luogu"]["passed_count"] >= 9
        assert summary["atcoder"]["contest_count"] >= 5
        assert summary["luogu"]["by_difficulty"]
        assert len(summary["daily"]) == summary["active_days_count"]


def test_invalid_tool_calls_are_reported_to_model(api, fake_upstreams: FakeUpstreams):
    _configure_key(api)
    fake_upstreams.queue_chat_tool_calls(
        [
            _tool_call("call-unknown", "no_such_tool", {}),
            _tool_call(
                "call-bad-days",
                "get_recent_activity_summary",
                {"days": 0},
            ),
            _tool_call(
                "call-bad-max-days",
                "get_recent_activity_summary",
                {"days": 367},
            ),
            _tool_call("call-bad-json", "add_important_date", "{not-json"),
        ]
    )
    fake_upstreams.queue_chat_message("部分工具调用失败")

    response = _chat(api)
    assert response.status_code == 200
    assert response.json()["reply"] == "部分工具调用失败"
    assert response.json()["actions"] == [
        {"name": "no_such_tool", "ok": False, "error": "未知工具：no_such_tool"},
        {
            "name": "get_recent_activity_summary",
            "ok": False,
            "error": "days 必须在 1 到 366 之间",
        },
        {
            "name": "get_recent_activity_summary",
            "ok": False,
            "error": "days 必须在 1 到 366 之间",
        },
        {
            "name": "add_important_date",
            "ok": False,
            "error": "工具参数 JSON 格式无效",
        },
    ]

    tool_messages = _tool_messages(fake_upstreams.chat_requests[1])
    assert len(tool_messages) == 4
    for message in tool_messages:
        assert "error" in json.loads(message["content"])


def test_upstream_error_and_network_boundaries(api, fake_upstreams: FakeUpstreams):
    _configure_key(api)

    status_cases = (
        (401, "DeepSeek API Key 无效或已过期，请到配置页更新后重试"),
        (403, "DeepSeek API Key 无效或已过期，请到配置页更新后重试"),
        (429, "DeepSeek API 请求过于频繁，请稍后重试"),
        (500, "DeepSeek API 请求失败（HTTP 500），请稍后重试"),
    )
    for status, expected_message in status_cases:
        fake_upstreams.queue_chat_error(status)
        response = _chat(api)
        assert response.status_code == 502
        assert response.json() == {"message": expected_message}
        assert DUMMY_KEY not in response.text

    fake_upstreams.queue_chat_raw(b"{not-json")
    response = _chat(api)
    assert response.status_code == 502
    assert response.json() == {"message": "DeepSeek API 返回了无法解析的响应"}

    fake_upstreams.queue_chat_message("")
    response = _chat(api)
    assert response.status_code == 502
    assert response.json() == {"message": "DeepSeek API 返回了空回复，请稍后重试"}

    fake_upstreams.queue_chat_raw(b"", drop_connection=True)
    response = _chat(api)
    assert response.status_code == 502
    assert response.json() == {"message": "无法连接 DeepSeek API，请稍后重试"}
    assert DUMMY_KEY not in response.text


def test_tool_call_round_limit(api, fake_upstreams: FakeUpstreams):
    _configure_key(api)
    for index in range(7):
        fake_upstreams.queue_chat_tool_calls(
            [_tool_call(f"call-loop-{index}", "list_important_dates", {})]
        )

    response = _chat(api)
    assert response.status_code == 502
    assert response.json() == {"message": "DeepSeek 工具调用次数过多，请稍后重试"}
    assert len(fake_upstreams.chat_requests) == 7
