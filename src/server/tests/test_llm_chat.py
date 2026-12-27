import copy
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import requests
from sqlalchemy.exc import OperationalError

from app.extensions import db
from app.models import ImportantDate
from app.services import llm as llm_service

PASSWORD = "correct-password"
CHAT_URL = "/api/llm/chat"
SETTINGS_URL = "/api/llm/settings"
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
DUMMY_KEY = "sk-test-llm-chat-dummy-key"
TOOL_NAMES = {
    "list_important_dates",
    "add_important_date",
    "delete_important_date",
    "get_recent_activity_summary",
    "get_upcoming_atcoder_contests",
}


@pytest.fixture()
def auth_headers(client, user_id):
    response = client.post("/api/auth/login", json={"password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.get_json()['access_token']}"}


def _configure_key(client, auth_headers, api_key=DUMMY_KEY):
    response = client.patch(
        SETTINGS_URL, headers=auth_headers, json={"api_key": api_key}
    )
    assert response.status_code == 200
    return response


class _FakeResponse:
    _UNSET = object()

    def __init__(self, status_code=200, payload=_UNSET, *, json_error=False):
        self.status_code = status_code
        self.payload = payload
        self.json_error = json_error

    def json(self):
        if self.json_error or self.payload is self._UNSET:
            raise ValueError("not json")
        return self.payload


class _FakePost:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, **kwargs):
        self.calls.append(
            {
                "url": url,
                "headers": copy.deepcopy(kwargs.get("headers")),
                "json": copy.deepcopy(kwargs.get("json")),
                "timeout": kwargs.get("timeout"),
            }
        )
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def _mock_post(monkeypatch, *responses):
    fake = _FakePost(responses)
    monkeypatch.setattr(llm_service.requests, "post", fake)
    return fake


def _response_message(content=None, tool_calls=None):
    message = {"role": "assistant", "content": content}
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    return _FakeResponse(200, {"choices": [{"message": message}]})


def _tool_call(call_id, name, arguments):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }


def test_chat_requires_jwt(client):
    payload = {"messages": [{"role": "user", "content": "你好"}]}
    for headers in ({}, {"Authorization": "Bearer invalid-token"}):
        response = client.post(CHAT_URL, headers=headers, json=payload)
        assert response.status_code == 401
        assert response.get_json()["message"]


def test_chat_without_api_key_returns_400_without_upstream_call(
    client, auth_headers, monkeypatch
):
    def fail_post(*args, **kwargs):
        raise AssertionError("DeepSeek API should not be called")

    monkeypatch.setattr(llm_service.requests, "post", fail_post)

    response = client.post(
        CHAT_URL,
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "你好"}]},
    )

    assert response.status_code == 400
    assert response.get_json() == {
        "message": "请先在配置页填写 DeepSeek API Key"
    }


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"messages": None},
        {"messages": "你好"},
        {"messages": {}},
        {"messages": []},
        {"messages": [None]},
        {"messages": ["你好"]},
        {"messages": [{"content": "你好"}]},
        {"messages": [{"role": None, "content": "你好"}]},
        {"messages": [{"role": "system", "content": "你好"}]},
        {"messages": [{"role": "tool", "content": "你好"}]},
        {"messages": [{"role": "assistant", "content": "你好"}]},
        {"messages": [{"role": "user"}]},
        {"messages": [{"role": "user", "content": None}]},
        {"messages": [{"role": "user", "content": ""}]},
        {"messages": [{"role": "user", "content": "   "}]},
        {"messages": [{"role": "user", "content": 123}]},
        {"messages": [{"role": "user", "content": ["你好"]}]},
        {"messages": [{"role": "user", "content": {"text": "你好"}}]},
        {"messages": [{"role": "user", "content": "x" * 8001}]},
        {
            "messages": [
                {"role": "user", "content": "你好"},
                {"role": "assistant", "content": "你好"},
            ]
        },
        {
            "messages": [
                {"role": "user", "content": "你好"},
                {"role": "assistant", "content": "   "},
                {"role": "user", "content": "再见"},
            ]
        },
        {
            "messages": [
                {"role": "user" if index % 2 == 0 else "assistant", "content": "x"}
                for index in range(50)
            ]
            + [{"role": "user", "content": "x"}]
        },
    ],
)
def test_chat_rejects_invalid_messages(
    client, auth_headers, monkeypatch, payload
):
    _configure_key(client, auth_headers)

    def fail_post(*args, **kwargs):
        raise AssertionError("DeepSeek API should not be called")

    monkeypatch.setattr(llm_service.requests, "post", fail_post)

    response = client.post(CHAT_URL, headers=auth_headers, json=payload)

    assert response.status_code == 400
    assert response.get_json()["message"]


def test_chat_rejects_missing_or_non_object_json(
    client, auth_headers, monkeypatch
):
    _configure_key(client, auth_headers)

    def fail_post(*args, **kwargs):
        raise AssertionError("DeepSeek API should not be called")

    monkeypatch.setattr(llm_service.requests, "post", fail_post)

    responses = [
        client.post(CHAT_URL, headers=auth_headers),
        client.post(CHAT_URL, headers=auth_headers, json=[]),
        client.post(CHAT_URL, headers=auth_headers, json="messages"),
        client.post(CHAT_URL, headers=auth_headers, json=123),
        client.post(
            CHAT_URL,
            headers=auth_headers,
            data="{",
            content_type="application/json",
        ),
        client.post(
            CHAT_URL,
            headers=auth_headers,
            data="null",
            content_type="application/json",
        ),
    ]
    for response in responses:
        assert response.status_code == 400
        assert response.get_json()["message"]


def test_chat_accepts_max_message_count_and_content_length(
    client, auth_headers, monkeypatch
):
    _configure_key(client, auth_headers)
    messages = [
        {"role": "user" if index % 2 == 0 else "assistant", "content": "x"}
        for index in range(49)
    ] + [{"role": "user", "content": "y" * 8000}]
    assert len(messages) == 50
    fake = _mock_post(monkeypatch, _response_message("完成"))

    response = client.post(CHAT_URL, headers=auth_headers, json={"messages": messages})

    assert response.status_code == 200
    assert response.get_json() == {"reply": "完成", "actions": []}
    sent_messages = fake.calls[0]["json"]["messages"]
    assert len(sent_messages) == 51
    assert sent_messages[-1] == {"role": "user", "content": "y" * 8000}


def test_chat_system_prompt_uses_shanghai_time_and_username():
    prompt = llm_service.build_system_prompt(
        "tester", datetime(2026, 12, 27, 17, 42, tzinfo=SHANGHAI_TZ)
    )

    assert "ACMTool" in prompt
    assert "tester" in prompt
    assert "2026-12-27" in prompt
    assert "星期日" in prompt
    assert "17:42" in prompt
    assert "Asia/Shanghai" in prompt
    assert "UTC+08:00" in prompt
    assert "YYYY-MM-DD" in prompt
    for tool_name in TOOL_NAMES:
        assert tool_name in prompt
    assert "删除重要日期前必须先用 list_important_dates" in prompt


def test_chat_sends_expected_request_and_returns_final_reply(
    client, auth_headers, monkeypatch, user_id
):
    _configure_key(client, auth_headers)
    fake = _mock_post(monkeypatch, _response_message("  这是回答\n第二行  "))

    response = client.post(
        CHAT_URL,
        headers=auth_headers,
        json={
            "messages": [
                {
                    "role": "user",
                    "content": "  你好\n世界  ",
                    "timestamp": "ignored",
                },
                {"role": "assistant", "content": "上一轮回答"},
                {"role": "user", "content": "今天做什么"},
            ],
            "conversation_id": "ignored",
        },
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "reply": "  这是回答\n第二行  ",
        "actions": [],
    }
    assert DUMMY_KEY not in response.get_data(as_text=True)

    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call["url"] == llm_service.DEEPSEEK_CHAT_URL
    assert call["headers"]["Authorization"] == f"Bearer {DUMMY_KEY}"
    assert call["headers"]["Content-Type"] == "application/json"
    assert call["timeout"] == llm_service.DEEPSEEK_REQUEST_TIMEOUT_SECONDS

    body = call["json"]
    assert body["model"] == "deepseek-flash"
    assert body["thinking"] == {"type": "disabled"}
    assert body["stream"] is False
    assert body["tool_choice"] == "auto"
    assert isinstance(body["temperature"], (int, float))
    assert isinstance(body["max_tokens"], int)
    assert {tool["function"]["name"] for tool in body["tools"]} == TOOL_NAMES
    assert all(tool["type"] == "function" for tool in body["tools"])
    assert "reasoning_content" not in body
    assert "extra_body" not in body
    assert DUMMY_KEY not in json.dumps(body, ensure_ascii=False)

    sent_messages = body["messages"]
    assert sent_messages[0]["role"] == "system"
    system_prompt = sent_messages[0]["content"]
    assert "ACMTool" in system_prompt
    assert "Asia/Shanghai" in system_prompt
    assert "tester" in system_prompt
    assert datetime.now(SHANGHAI_TZ).strftime("%Y-%m-%d") in system_prompt
    assert len(sent_messages) == 4
    assert sent_messages[1] == {"role": "user", "content": "  你好\n世界  "}
    assert sent_messages[2] == {"role": "assistant", "content": "上一轮回答"}
    assert sent_messages[3] == {"role": "user", "content": "今天做什么"}


def test_chat_executes_multiple_tool_calls_and_returns_actions(
    app, client, auth_headers, monkeypatch, user_id
):
    _configure_key(client, auth_headers)
    add_call = _tool_call(
        "call_add",
        "add_important_date",
        json.dumps({"date": "2027-01-02", "name": "期中考试"}, ensure_ascii=False),
    )
    list_call = _tool_call("call_list", "list_important_dates", "{}")
    fake = _mock_post(
        monkeypatch,
        _response_message(None, [add_call, list_call]),
        _response_message("已添加并列出重要日期"),
    )

    response = client.post(
        CHAT_URL,
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "添加期中考试并列出重要日期"}]},
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "reply": "已添加并列出重要日期",
        "actions": [
            {"name": "add_important_date", "ok": True, "error": None},
            {"name": "list_important_dates", "ok": True, "error": None},
        ],
    }
    assert len(fake.calls) == 2

    second_messages = fake.calls[1]["json"]["messages"]
    assert second_messages[0]["role"] == "system"
    assert second_messages[1] == {
        "role": "user",
        "content": "添加期中考试并列出重要日期",
    }
    assert second_messages[2] == {
        "role": "assistant",
        "content": None,
        "tool_calls": [add_call, list_call],
    }
    add_result_message = second_messages[3]
    list_result_message = second_messages[4]
    assert add_result_message["role"] == "tool"
    assert add_result_message["tool_call_id"] == "call_add"
    assert "期中考试" in add_result_message["content"]
    assert "\\u671f" not in add_result_message["content"]
    add_result = json.loads(add_result_message["content"])
    created = add_result["important_date"]
    assert set(created) == {"id", "date", "name"}
    assert created["date"] == "2027-01-02"
    assert created["name"] == "期中考试"

    assert list_result_message["role"] == "tool"
    assert list_result_message["tool_call_id"] == "call_list"
    assert json.loads(list_result_message["content"]) == {
        "important_dates": [created]
    }

    with app.app_context():
        stored = db.session.get(ImportantDate, created["id"])
        assert stored is not None
        assert stored.user_id == user_id
        assert stored.date.isoformat() == "2027-01-02"
        assert stored.name == "期中考试"
    assert DUMMY_KEY not in response.get_data(as_text=True)


def test_chat_tool_errors_do_not_break_chat(
    client, auth_headers, monkeypatch
):
    _configure_key(client, auth_headers)
    tool_calls = [
        _tool_call("call_unknown", "not_a_registered_tool", "{}"),
        _tool_call("call_bad_json", "get_recent_activity_summary", "not-json"),
        _tool_call("call_extra", "list_important_dates", '{"extra": 1}'),
        _tool_call("call_missing", "delete_important_date", '{"id": 999999}'),
    ]
    fake = _mock_post(
        monkeypatch,
        _response_message(None, tool_calls),
        _response_message("工具调用失败了"),
    )

    response = client.post(
        CHAT_URL,
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "试试工具"}]},
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["reply"] == "工具调用失败了"
    assert data["actions"] == [
        {
            "name": "not_a_registered_tool",
            "ok": False,
            "error": "未知工具：not_a_registered_tool",
        },
        {
            "name": "get_recent_activity_summary",
            "ok": False,
            "error": "工具参数 JSON 格式无效",
        },
        {
            "name": "list_important_dates",
            "ok": False,
            "error": "未知参数：extra",
        },
        {
            "name": "delete_important_date",
            "ok": False,
            "error": "重要日期不存在",
        },
    ]
    assert len(fake.calls) == 2
    tool_messages = fake.calls[1]["json"]["messages"][3:]
    assert [message["role"] for message in tool_messages] == ["tool"] * 4
    assert [message["tool_call_id"] for message in tool_messages] == [
        call["id"] for call in tool_calls
    ]
    for message in tool_messages:
        assert "error" in json.loads(message["content"])


def test_chat_limits_tool_rounds(
    client, auth_headers, monkeypatch
):
    _configure_key(client, auth_headers)
    tool_call = _tool_call("call_list", "list_important_dates", "{}")
    responses = [
        _response_message(None, [tool_call])
        for _ in range(llm_service.MAX_TOOL_ROUNDS + 1)
    ]
    fake = _mock_post(monkeypatch, *responses)

    response = client.post(
        CHAT_URL,
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "一直调用工具"}]},
    )

    assert response.status_code == 502
    assert "工具调用次数过多" in response.get_json()["message"]
    assert len(fake.calls) == llm_service.MAX_TOOL_ROUNDS + 1


@pytest.mark.parametrize(
    ("content", "tool_calls"),
    [
        (None, None),
        ("", None),
        ("   ", None),
    ],
)
def test_chat_rejects_empty_final_content(
    client, auth_headers, monkeypatch, content, tool_calls
):
    _configure_key(client, auth_headers)
    _mock_post(monkeypatch, _response_message(content, tool_calls))

    response = client.post(
        CHAT_URL,
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "你好"}]},
    )

    assert response.status_code == 502
    assert "空回复" in response.get_json()["message"]


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        ({"error": {"message": f"bad key {DUMMY_KEY}"}}, "无法解析"),
        (None, "无法解析"),
        ([], "无法解析"),
        ({}, "无法解析"),
        ({"choices": "x"}, "无法解析"),
        ({"choices": []}, "无法解析"),
        ({"choices": [None]}, "无法解析"),
        ({"choices": [{}]}, "无法解析"),
        ({"choices": [{"message": None}]}, "无法解析"),
        ({"choices": [{"message": []}]}, "无法解析"),
        (
            {"choices": [{"message": {"role": "assistant", "content": "x", "tool_calls": "x"}}]},
            "无法解析",
        ),
        (
            {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "x",
                            "tool_calls": [{"id": "call", "function": None}],
                        }
                    }
                ]
            },
            "无法解析",
        ),
        (
            {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "x",
                            "tool_calls": [
                                {
                                    "id": "call",
                                    "type": "function",
                                    "function": {
                                        "name": "list_important_dates",
                                        "arguments": {},
                                    },
                                }
                            ],
                        }
                    }
                ]
            },
            "无法解析",
        ),
    ],
)
def test_chat_maps_invalid_upstream_payloads_to_502(
    client, auth_headers, monkeypatch, payload, fragment
):
    _configure_key(client, auth_headers)
    _mock_post(monkeypatch, _FakeResponse(200, payload))

    response = client.post(
        CHAT_URL,
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "你好"}]},
    )

    assert response.status_code == 502
    assert fragment in response.get_json()["message"]
    assert DUMMY_KEY not in response.get_data(as_text=True)


def test_chat_maps_invalid_upstream_json_to_502(
    client, auth_headers, monkeypatch
):
    _configure_key(client, auth_headers)
    _mock_post(monkeypatch, _FakeResponse(200, json_error=True))

    response = client.post(
        CHAT_URL,
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "你好"}]},
    )

    assert response.status_code == 502
    assert "无法解析" in response.get_json()["message"]


@pytest.mark.parametrize(
    ("status_code", "fragment"),
    [
        (401, "DeepSeek API Key 无效或已过期"),
        (403, "DeepSeek API Key 无效或已过期"),
        (429, "请求过于频繁"),
        (500, "HTTP 500"),
        (503, "HTTP 503"),
    ],
)
def test_chat_maps_upstream_http_errors_to_502_without_leaking_details(
    client, auth_headers, monkeypatch, status_code, fragment
):
    _configure_key(client, auth_headers)
    upstream_body = {
        "error": {
            "message": f"upstream failure for {DUMMY_KEY}",
            "type": "authentication_error",
        }
    }
    _mock_post(monkeypatch, _FakeResponse(status_code, upstream_body))

    response = client.post(
        CHAT_URL,
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "你好"}]},
    )

    assert response.status_code == 502
    message = response.get_json()["message"]
    assert fragment in message
    assert "upstream failure" not in message
    assert DUMMY_KEY not in response.get_data(as_text=True)


@pytest.mark.parametrize(
    "exception",
    [
        requests.Timeout(f"timeout {DUMMY_KEY}"),
        requests.ConnectionError(f"connection failed {DUMMY_KEY}"),
        requests.RequestException(f"request failed {DUMMY_KEY}"),
    ],
)
def test_chat_maps_network_errors_to_502(
    client, auth_headers, monkeypatch, exception
):
    _configure_key(client, auth_headers)
    _mock_post(monkeypatch, exception)

    response = client.post(
        CHAT_URL,
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "你好"}]},
    )

    assert response.status_code == 502
    assert response.get_json()["message"] == "无法连接 DeepSeek API，请稍后重试"
    assert DUMMY_KEY not in response.get_data(as_text=True)


def test_chat_returns_503_when_tool_database_is_unavailable(
    client, auth_headers, monkeypatch
):
    _configure_key(client, auth_headers)

    def fail_list(*args, **kwargs):
        raise OperationalError("SELECT", {}, Exception("no such table"))

    monkeypatch.setattr(
        llm_service.llm_tools.important_dates_service,
        "list_important_dates",
        fail_list,
    )
    _mock_post(
        monkeypatch,
        _response_message(
            None, [_tool_call("call_list", "list_important_dates", "{}")]
        ),
    )

    response = client.post(
        CHAT_URL,
        headers=auth_headers,
        json={"messages": [{"role": "user", "content": "列出重要日期"}]},
    )

    assert response.status_code == 503
    assert response.get_json()["message"] == "数据库尚未初始化，请先运行数据库迁移"
