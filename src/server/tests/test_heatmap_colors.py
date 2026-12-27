import pytest
from flask_jwt_extended import create_access_token

from app.extensions import db
from app.models import User

PASSWORD = "correct-password"
COLORS_URL = "/api/activity/colors"
ACCOUNTS_URL = "/api/activity/accounts"


@pytest.fixture()
def auth_headers(client, user_id):
    response = client.post("/api/auth/login", json={"password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.get_json()['access_token']}"}


def _headers_for_new_user(app, username):
    with app.app_context():
        user = User(username=username)
        user.set_password(PASSWORD)
        db.session.add(user)
        db.session.commit()
        token = create_access_token(identity=str(user.id))
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("method", ["get", "patch"])
def test_colors_require_jwt(client, method):
    responses = [
        getattr(client, method)(COLORS_URL),
        getattr(client, method)(
            COLORS_URL, headers={"Authorization": "Bearer invalid-token"}
        ),
    ]
    for response in responses:
        assert response.status_code == 401
        assert response.get_json()["message"]


def test_colors_start_as_null(client, auth_headers):
    response = client.get(COLORS_URL, headers=auth_headers)

    assert response.status_code == 200
    assert response.get_json() == {"low_color": None, "high_color": None}


def test_patch_colors_saves_lowercased_values(app, client, auth_headers, user_id):
    response = client.patch(
        COLORS_URL,
        headers=auth_headers,
        json={"low_color": "#ABCDEF", "high_color": "#1A2b3C"},
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "low_color": "#abcdef",
        "high_color": "#1a2b3c",
    }
    assert client.get(COLORS_URL, headers=auth_headers).get_json() == {
        "low_color": "#abcdef",
        "high_color": "#1a2b3c",
    }
    with app.app_context():
        user = db.session.get(User, user_id)
        assert user.heatmap_low_color == "#abcdef"
        assert user.heatmap_high_color == "#1a2b3c"

    response = client.patch(
        COLORS_URL,
        headers=auth_headers,
        json={"low_color": "#000000", "high_color": "#FFFFFF"},
    )
    assert response.status_code == 200
    assert response.get_json() == {
        "low_color": "#000000",
        "high_color": "#ffffff",
    }


def test_patch_colors_with_both_null_clears_values(
    app, client, auth_headers, user_id
):
    client.patch(
        COLORS_URL,
        headers=auth_headers,
        json={"low_color": "#112233", "high_color": "#445566"},
    )

    response = client.patch(
        COLORS_URL,
        headers=auth_headers,
        json={"low_color": None, "high_color": None},
    )

    assert response.status_code == 200
    assert response.get_json() == {"low_color": None, "high_color": None}
    assert client.get(COLORS_URL, headers=auth_headers).get_json() == {
        "low_color": None,
        "high_color": None,
    }
    with app.app_context():
        user = db.session.get(User, user_id)
        assert user.heatmap_low_color is None
        assert user.heatmap_high_color is None

    again = client.patch(
        COLORS_URL,
        headers=auth_headers,
        json={"low_color": None, "high_color": None},
    )
    assert again.status_code == 200
    assert again.get_json() == {"low_color": None, "high_color": None}


def test_patch_colors_ignores_unknown_fields(client, auth_headers):
    response = client.patch(
        COLORS_URL,
        headers=auth_headers,
        json={
            "low_color": "#FFFFFF",
            "high_color": "#000000",
            "theme": "dark",
        },
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "low_color": "#ffffff",
        "high_color": "#000000",
    }


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"low_color": "#000000"},
        {"high_color": "#000000"},
        {"low_color": "#000000", "unknown": "x"},
        {"unknown": "x", "high_color": "#ffffff"},
        {"low_color": None, "high_color": "#123456"},
        {"low_color": "#123456", "high_color": None},
        {"low_color": None, "high_color": "#123456", "unknown": "x"},
        {"low_color": "#fff", "high_color": "#000000"},
        {"low_color": "#000000", "high_color": "#fff"},
        {"low_color": "ffffff", "high_color": "#000000"},
        {"low_color": "#GGGGGG", "high_color": "#000000"},
        {"low_color": "#000000", "high_color": "#12345g"},
        {"low_color": " #000000", "high_color": "#000000"},
        {"low_color": "#000000 ", "high_color": "#000000"},
        {"low_color": "red", "high_color": "#000000"},
        {"low_color": "", "high_color": "#000000"},
        {"low_color": "#000000", "high_color": ""},
        {"low_color": 123, "high_color": "#000000"},
        {"low_color": "#000000", "high_color": 123456},
        {"low_color": True, "high_color": "#000000"},
        {"low_color": None, "high_color": 123},
        {"low_color": 123, "high_color": None},
        {"low_color": "#000000", "high_color": []},
        {"low_color": {"hex": "#000000"}, "high_color": "#000000"},
    ],
)
def test_patch_colors_rejects_invalid_payloads(client, auth_headers, payload):
    response = client.patch(COLORS_URL, headers=auth_headers, json=payload)

    assert response.status_code == 400
    assert response.get_json()["message"]


def test_invalid_color_patch_does_not_change_saved_colors(client, auth_headers):
    client.patch(
        COLORS_URL,
        headers=auth_headers,
        json={"low_color": "#112233", "high_color": "#445566"},
    )

    response = client.patch(
        COLORS_URL,
        headers=auth_headers,
        json={"low_color": "#ffffff", "high_color": "not-a-color"},
    )

    assert response.status_code == 400
    assert response.get_json()["message"]
    assert client.get(COLORS_URL, headers=auth_headers).get_json() == {
        "low_color": "#112233",
        "high_color": "#445566",
    }


def test_patch_colors_rejects_missing_or_non_object_json(client, auth_headers):
    responses = [
        client.patch(COLORS_URL, headers=auth_headers),
        client.patch(COLORS_URL, headers=auth_headers, json=[]),
        client.patch(COLORS_URL, headers=auth_headers, json="colors"),
        client.patch(COLORS_URL, headers=auth_headers, json=123),
        client.patch(
            COLORS_URL, headers=auth_headers, data="{", content_type="application/json"
        ),
        client.patch(
            COLORS_URL,
            headers=auth_headers,
            data="null",
            content_type="application/json",
        ),
    ]

    for response in responses:
        assert response.status_code == 400
        assert response.get_json()["message"]

    assert client.get(COLORS_URL, headers=auth_headers).get_json() == {
        "low_color": None,
        "high_color": None,
    }


def test_colors_do_not_change_activity_accounts(
    app, client, auth_headers, user_id
):
    with app.app_context():
        user = db.session.get(User, user_id)
        user.luogu_uid = "898989"
        user.atcoder_handle = "voidname"
        db.session.commit()

    response = client.patch(
        COLORS_URL,
        headers=auth_headers,
        json={"low_color": "#112233", "high_color": "#445566"},
    )
    assert response.status_code == 200

    accounts = client.get(ACCOUNTS_URL, headers=auth_headers)
    assert accounts.status_code == 200
    assert accounts.get_json() == {
        "luogu_uid": "898989",
        "atcoder_handle": "voidname",
    }

    accounts_update = client.patch(
        ACCOUNTS_URL, headers=auth_headers, json={"luogu_uid": "123456"}
    )
    assert accounts_update.status_code == 200
    assert client.get(COLORS_URL, headers=auth_headers).get_json() == {
        "low_color": "#112233",
        "high_color": "#445566",
    }


def test_colors_are_isolated_per_user(app, client, auth_headers):
    response = client.patch(
        COLORS_URL,
        headers=auth_headers,
        json={"low_color": "#112233", "high_color": "#445566"},
    )
    assert response.status_code == 200

    other_headers = _headers_for_new_user(app, "other-user")
    assert client.get(COLORS_URL, headers=other_headers).get_json() == {
        "low_color": None,
        "high_color": None,
    }

    other_response = client.patch(
        COLORS_URL,
        headers=other_headers,
        json={"low_color": "#AABBCC", "high_color": "#DDEEFF"},
    )
    assert other_response.status_code == 200
    assert other_response.get_json() == {
        "low_color": "#aabbcc",
        "high_color": "#ddeeff",
    }
    assert client.get(COLORS_URL, headers=auth_headers).get_json() == {
        "low_color": "#112233",
        "high_color": "#445566",
    }
