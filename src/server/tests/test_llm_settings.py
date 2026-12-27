import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.extensions import db
from app.models import User

PASSWORD = "correct-password"
SETTINGS_URL = "/api/llm/settings"
CHAT_URL = "/api/llm/chat"
MODEL = "deepseek-flash"


@pytest.fixture()
def auth_headers(client, user_id):
    response = client.post("/api/auth/login", json={"password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.get_json()['access_token']}"}


def _stored_api_key(app, user_id):
    with app.app_context():
        return db.session.get(User, user_id).deepseek_api_key


@pytest.mark.parametrize("method", ["get", "patch"])
def test_settings_require_jwt(client, method):
    request = getattr(client, method)
    request_kwargs = {"json": {"api_key": "dummy"}} if method == "patch" else {}

    for headers in ({}, {"Authorization": "Bearer invalid-token"}):
        response = request(SETTINGS_URL, headers=headers, **request_kwargs)
        assert response.status_code == 401
        assert response.get_json()["message"]


def test_settings_initially_report_no_key(client, auth_headers):
    response = client.get(SETTINGS_URL, headers=auth_headers)

    assert response.status_code == 200
    assert response.get_json() == {
        "has_api_key": False,
        "model": MODEL,
    }


def test_patch_saves_trimmed_key_without_echoing_it(
    app, client, auth_headers, user_id
):
    api_key = "  sk-test-dummy-key-123  "
    response = client.patch(
        SETTINGS_URL,
        headers=auth_headers,
        json={"api_key": api_key, "ignored_field": "ignored"},
    )

    assert response.status_code == 200
    assert response.get_json() == {"has_api_key": True, "model": MODEL}
    assert "sk-test-dummy-key-123" not in response.get_data(as_text=True)
    assert _stored_api_key(app, user_id) == "sk-test-dummy-key-123"

    follow_up = client.get(SETTINGS_URL, headers=auth_headers)
    assert follow_up.status_code == 200
    assert follow_up.get_json() == {"has_api_key": True, "model": MODEL}
    assert "sk-test-dummy-key-123" not in follow_up.get_data(as_text=True)


def test_patch_null_clears_key(app, client, auth_headers, user_id):
    saved = client.patch(
        SETTINGS_URL, headers=auth_headers, json={"api_key": "dummy-key"}
    )
    assert saved.status_code == 200
    assert _stored_api_key(app, user_id) == "dummy-key"

    response = client.patch(
        SETTINGS_URL, headers=auth_headers, json={"api_key": None}
    )

    assert response.status_code == 200
    assert response.get_json() == {"has_api_key": False, "model": MODEL}
    assert _stored_api_key(app, user_id) is None


def test_patch_accepts_trimmed_key_at_max_length(
    app, client, auth_headers, user_id
):
    max_key = "k" * 255

    response = client.patch(
        SETTINGS_URL,
        headers=auth_headers,
        json={"api_key": f"  {max_key}  "},
    )

    assert response.status_code == 200
    assert response.get_json()["has_api_key"] is True
    assert max_key not in response.get_data(as_text=True)
    assert _stored_api_key(app, user_id) == max_key


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"other": "value"},
        {"api_key": ""},
        {"api_key": "   "},
        {"api_key": 123},
        {"api_key": 0},
        {"api_key": True},
        {"api_key": []},
        {"api_key": {"value": "key"}},
        {"api_key": "k" * 256},
        {"api_key": f"  {'k' * 256}  "},
    ],
)
def test_patch_rejects_missing_or_invalid_api_key(
    app, client, auth_headers, user_id, payload
):
    response = client.patch(SETTINGS_URL, headers=auth_headers, json=payload)

    assert response.status_code == 400
    assert response.get_json()["message"]
    assert _stored_api_key(app, user_id) is None
    if isinstance(payload.get("api_key"), str) and payload["api_key"].strip():
        assert payload["api_key"] not in response.get_data(as_text=True)


def test_patch_rejects_missing_or_non_object_json(app, client, auth_headers, user_id):
    responses = [
        client.patch(SETTINGS_URL, headers=auth_headers),
        client.patch(SETTINGS_URL, headers=auth_headers, json=[]),
        client.patch(SETTINGS_URL, headers=auth_headers, json="api_key"),
        client.patch(SETTINGS_URL, headers=auth_headers, json=123),
        client.patch(
            SETTINGS_URL,
            headers=auth_headers,
            data="{",
            content_type="application/json",
        ),
        client.patch(
            SETTINGS_URL,
            headers=auth_headers,
            data="null",
            content_type="application/json",
        ),
    ]

    for response in responses:
        assert response.status_code == 400
        assert response.get_json()["message"]
    assert _stored_api_key(app, user_id) is None


def test_patch_unknown_fields_are_ignored(app, client, auth_headers, user_id):
    response = client.patch(
        SETTINGS_URL,
        headers=auth_headers,
        json={"api_key": "  dummy-key  ", "unknown": {"nested": True}},
    )

    assert response.status_code == 200
    assert response.get_json() == {"has_api_key": True, "model": MODEL}
    assert _stored_api_key(app, user_id) == "dummy-key"


def test_llm_routes_return_503_when_database_not_migrated(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'unmigrated.db'}",
            "JWT_SECRET_KEY": "test-jwt-secret-key-that-is-at-least-32-bytes",
        }
    )
    with app.app_context():
        token = create_access_token(identity="1")
    client = app.test_client()
    headers = {"Authorization": f"Bearer {token}"}

    responses = [
        client.get(SETTINGS_URL, headers=headers),
        client.patch(
            SETTINGS_URL, headers=headers, json={"api_key": "dummy-key"}
        ),
        client.post(
            CHAT_URL,
            headers=headers,
            json={"messages": [{"role": "user", "content": "你好"}]},
        ),
    ]

    for response in responses:
        assert response.status_code == 503
        assert "数据库尚未初始化" in response.get_json()["message"]
