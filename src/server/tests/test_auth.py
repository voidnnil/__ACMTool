import pytest
from flask_jwt_extended import decode_token
from werkzeug.security import check_password_hash

from app import create_app
from app.extensions import db
from app.models import User

PASSWORD = "correct-password"
LOGIN_URL = "/api/auth/login"
ME_URL = "/api/auth/me"


def _login(client, password=PASSWORD):
    return client.post(LOGIN_URL, json={"password": password})


def _auth_headers(client, password=PASSWORD):
    token = _login(client, password).get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_jwt_secret_falls_back_to_secret_key(monkeypatch, tmp_path):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'fallback.db'}",
            "SECRET_KEY": "override-secret-key-that-is-at-least-32-bytes",
        }
    )

    assert app.config["JWT_SECRET_KEY"] == app.config["SECRET_KEY"]


def test_login_without_initialized_user_returns_503(client):
    response = _login(client)

    assert response.status_code == 503
    assert "init_user.py" in response.get_json()["message"]


def test_login_without_users_table_returns_503(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'unmigrated.db'}",
            "JWT_SECRET_KEY": "test-jwt-secret-key-that-is-at-least-32-bytes",
        }
    )

    response = app.test_client().post(LOGIN_URL, json={"password": PASSWORD})

    assert response.status_code == 503
    message = response.get_json()["message"]
    assert "db upgrade" in message
    assert "init_user.py" in message


def test_login_with_correct_password_returns_token_and_username(app, client, user_id):
    response = _login(client)

    assert response.status_code == 200
    data = response.get_json()
    assert data["username"] == "tester"
    assert set(data) == {"access_token", "username"}

    with app.app_context():
        payload = decode_token(data["access_token"])
    assert payload["sub"] == str(user_id)
    assert payload["exp"] - payload["iat"] == 7 * 24 * 60 * 60


def test_login_with_wrong_password_returns_401(client, user_id):
    response = _login(client, "wrong-password")

    assert response.status_code == 401
    assert response.get_json()["message"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"password": ""},
        {"password": "   "},
        {"password": None},
        {"password": 123},
    ],
)
def test_login_rejects_invalid_password_payload(client, user_id, payload):
    response = client.post(LOGIN_URL, json=payload)

    assert response.status_code == 400
    assert response.get_json()["message"]


def test_login_rejects_missing_or_non_object_json(client, user_id):
    responses = [
        client.post(LOGIN_URL),
        client.post(LOGIN_URL, json=["not-an-object"]),
        client.post(LOGIN_URL, data="{", content_type="application/json"),
    ]

    for response in responses:
        assert response.status_code == 400
        assert response.get_json()["message"]


def test_password_is_stored_as_hash(app, user_id):
    with app.app_context():
        user = db.session.get(User, user_id)
        assert user.password_hash != PASSWORD
        assert check_password_hash(user.password_hash, PASSWORD)


def test_me_requires_token(client, user_id):
    missing_token = client.get(ME_URL)
    invalid_token = client.get(ME_URL, headers={"Authorization": "Bearer invalid-token"})

    for response in (missing_token, invalid_token):
        assert response.status_code == 401
        assert response.get_json()["message"]


def test_me_returns_current_username(client, user_id):
    response = client.get(ME_URL, headers=_auth_headers(client))

    assert response.status_code == 200
    assert response.get_json() == {"username": "tester"}


def test_me_returns_401_when_token_user_no_longer_exists(app, client, user_id):
    headers = _auth_headers(client)
    with app.app_context():
        db.session.delete(db.session.get(User, user_id))
        db.session.commit()

    response = client.get(ME_URL, headers=headers)

    assert response.status_code == 401
    assert response.get_json()["message"]


def test_update_username_and_me_reflects_it(client, user_id):
    headers = _auth_headers(client)

    response = client.patch(ME_URL, json={"username": "  renamed  "}, headers=headers)

    assert response.status_code == 200
    assert response.get_json() == {"username": "renamed"}
    assert client.get(ME_URL, headers=headers).get_json() == {"username": "renamed"}
    assert _login(client).get_json()["username"] == "renamed"


def test_update_me_requires_token(client, user_id):
    response = client.patch(ME_URL, json={"username": "renamed"})

    assert response.status_code == 401
    assert response.get_json()["message"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"current_password": PASSWORD},
        {"username": None},
        {"username": 123},
        {"username": ""},
        {"username": "   "},
        {"username": []},
    ],
)
def test_update_me_rejects_invalid_payload(client, user_id, payload):
    response = client.patch(ME_URL, json=payload, headers=_auth_headers(client))

    assert response.status_code == 400
    assert response.get_json()["message"]


@pytest.mark.parametrize(
    "payload",
    [
        {"new_password": "new-password"},
        {"new_password": "new-password", "current_password": ""},
        {"new_password": "new-password", "current_password": None},
        {"new_password": "new-password", "current_password": 123},
    ],
)
def test_update_password_requires_current_password(client, user_id, payload):
    response = client.patch(ME_URL, json=payload, headers=_auth_headers(client))

    assert response.status_code == 400
    assert response.get_json()["message"]
    assert _login(client).status_code == 200
    assert _login(client, "new-password").status_code == 401


def test_update_password_rejects_wrong_current_password(client, user_id):
    payload = {"new_password": "new-password", "current_password": "wrong-password"}

    response = client.patch(ME_URL, json=payload, headers=_auth_headers(client))

    assert response.status_code == 400
    assert response.get_json()["message"]
    assert _login(client).status_code == 200
    assert _login(client, "new-password").status_code == 401


@pytest.mark.parametrize("new_password", ["", "   ", None, 123])
def test_update_password_rejects_empty_new_password(client, user_id, new_password):
    payload = {"new_password": new_password, "current_password": PASSWORD}

    response = client.patch(ME_URL, json=payload, headers=_auth_headers(client))

    assert response.status_code == 400
    assert response.get_json()["message"]
    assert _login(client).status_code == 200


def test_update_password_replaces_old_password(client, user_id):
    headers = _auth_headers(client)
    payload = {"current_password": PASSWORD, "new_password": "new-password"}

    response = client.patch(ME_URL, json=payload, headers=headers)

    assert response.status_code == 200
    assert response.get_json() == {"username": "tester"}
    assert _login(client).status_code == 401
    assert _login(client, "new-password").status_code == 200
    assert client.get(ME_URL, headers=headers).status_code == 200


def test_update_username_and_password_together(client, user_id):
    headers = _auth_headers(client)
    payload = {
        "username": "  renamed  ",
        "current_password": PASSWORD,
        "new_password": "new-password",
    }

    response = client.patch(ME_URL, json=payload, headers=headers)

    assert response.status_code == 200
    assert response.get_json() == {"username": "renamed"}
    assert client.get(ME_URL, headers=headers).get_json() == {"username": "renamed"}
    assert _login(client).status_code == 401
    login_response = _login(client, "new-password")
    assert login_response.status_code == 200
    assert login_response.get_json()["username"] == "renamed"


def test_update_is_atomic_when_password_validation_fails(client, user_id):
    headers = _auth_headers(client)
    payload = {
        "username": "renamed",
        "current_password": "wrong-password",
        "new_password": "new-password",
    }

    response = client.patch(ME_URL, json=payload, headers=headers)

    assert response.status_code == 400
    assert client.get(ME_URL, headers=headers).get_json() == {"username": "tester"}
    assert _login(client).status_code == 200
    assert _login(client, "new-password").status_code == 401
