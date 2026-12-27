from __future__ import annotations

from tests.support.fake_upstreams import FakeUpstreams


def _configure_key(api, key: str) -> None:
    response = api.patch("/api/llm/settings", json={"api_key": key})
    assert response.status_code == 200
    assert response.json()["has_api_key"] is True


def test_llm_api_key_boundaries(api, fake_upstreams: FakeUpstreams):
    invalid_payloads = (
        {},
        {"api_key": ""},
        {"api_key": "   "},
        {"api_key": 123},
        {"api_key": ["sk-test"]},
        {"api_key": "x" * 256},
        [],
        "not-an-object",
    )
    for payload in invalid_payloads:
        response = api.patch("/api/llm/settings", json=payload)
        assert response.status_code == 400, (payload, response.text)

    maximum_key = "sk-" + "z" * 252
    saved = api.patch("/api/llm/settings", json={"api_key": f"  {maximum_key}  "})
    assert saved.status_code == 200
    assert saved.json()["has_api_key"] is True
    assert maximum_key not in saved.text
    listed = api.get("/api/llm/settings")
    assert listed.status_code == 200
    assert listed.json()["has_api_key"] is True
    assert maximum_key not in listed.text

    saved_short = api.patch("/api/llm/settings", json={"api_key": "Z"})
    assert saved_short.status_code == 200
    assert saved_short.json()["has_api_key"] is True

    cleared = api.patch("/api/llm/settings", json={"api_key": None})
    assert cleared.status_code == 200
    assert cleared.json()["has_api_key"] is False

    no_key_chat = api.post(
        "/api/llm/chat",
        json={"messages": [{"role": "user", "content": "hello"}]},
    )
    assert no_key_chat.status_code == 400
    assert no_key_chat.json() == {"message": "请先在配置页填写 DeepSeek API Key"}
    assert fake_upstreams.chat_requests == []


def test_chat_message_boundaries(api, fake_upstreams: FakeUpstreams):
    _configure_key(api, "sk-chat-boundary-key")

    invalid_payloads = (
        {},
        {"messages": []},
        {"messages": "hello"},
        {"messages": [None]},
        {"messages": [{"role": "system", "content": "hello"}]},
        {"messages": [{"role": "tool", "content": "hello"}]},
        {"messages": [{"role": "user", "content": ""}]},
        {"messages": [{"role": "user", "content": "   "}]},
        {"messages": [{"role": "assistant", "content": "hello"}]},
        {"messages": [{"role": "user", "content": "x" * 8001}]},
        {
            "messages": [
                {"role": "user", "content": "hello"}
                for _ in range(51)
            ]
        },
    )
    for payload in invalid_payloads:
        response = api.post("/api/llm/chat", json=payload)
        assert response.status_code == 400, (payload.keys(), response.text)

    assert fake_upstreams.chat_requests == []

    fake_upstreams.queue_chat_message("8000 chars accepted")
    max_length_response = api.post(
        "/api/llm/chat",
        json={"messages": [{"role": "user", "content": "x" * 8000}]},
    )
    assert max_length_response.status_code == 200
    assert max_length_response.json()["reply"] == "8000 chars accepted"

    messages = [
        {
            "role": "user" if index % 2 == 0 else "assistant",
            "content": f"history-{index}",
        }
        for index in range(49)
    ]
    messages.append({"role": "user", "content": "final question"})
    assert len(messages) == 50
    assert messages[-1]["role"] == "user"

    fake_upstreams.queue_chat_message("50 messages accepted")
    max_count_response = api.post("/api/llm/chat", json={"messages": messages})
    assert max_count_response.status_code == 200
    assert max_count_response.json()["reply"] == "50 messages accepted"
    assert len(fake_upstreams.chat_requests) == 2
