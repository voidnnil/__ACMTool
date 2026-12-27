from datetime import datetime

import pytest
from sqlalchemy import select

from app.extensions import db
from app.models import (
    ActivitySyncState,
    AtCoderContestParticipation,
    LuoguPassedProblem,
    LuoguPracticeSnapshot,
    User,
)

PASSWORD = "correct-password"
ACCOUNTS_URL = "/api/activity/accounts"


@pytest.fixture()
def auth_headers(client, user_id):
    response = client.post("/api/auth/login", json={"password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.get_json()['access_token']}"}


def _seed_source_rows(app, user_id):
    with app.app_context():
        user = db.session.get(User, user_id)
        user.luogu_uid = "898989"
        user.atcoder_handle = "voidname"
        db.session.add_all(
            [
                LuoguPassedProblem(
                    user_id=user_id,
                    problem_id="P1",
                    difficulty_key="red",
                    first_passed_at=datetime(2026, 12, 1, 12, 0),
                ),
                LuoguPracticeSnapshot(
                    user_id=user_id,
                    problem_id="P1",
                    difficulty_key="red",
                    first_seen_at=datetime(2026, 12, 1, 12, 0),
                ),
                AtCoderContestParticipation(
                    user_id=user_id,
                    contest_id="abc343",
                    contest_name="Contest abc343",
                    contest_series="abc",
                    started_at=datetime(2024, 3, 2, 12, 0),
                    rating_before=54,
                    rating_after=109,
                ),
                ActivitySyncState(
                    user_id=user_id,
                    provider="luogu",
                    account="898989",
                    last_synced_at=datetime(2026, 12, 1, 12, 0),
                ),
                ActivitySyncState(
                    user_id=user_id,
                    provider="atcoder",
                    account="voidname",
                    last_synced_at=datetime(2026, 12, 1, 12, 0),
                ),
            ]
        )
        db.session.commit()


def _counts(app, user_id):
    with app.app_context():
        return {
            "luogu_activities": len(
                db.session.scalars(
                    select(LuoguPassedProblem).where(
                        LuoguPassedProblem.user_id == user_id
                    )
                ).all()
            ),
            "luogu_snapshots": len(
                db.session.scalars(
                    select(LuoguPracticeSnapshot).where(
                        LuoguPracticeSnapshot.user_id == user_id
                    )
                ).all()
            ),
            "atcoder": len(
                db.session.scalars(
                    select(AtCoderContestParticipation).where(
                        AtCoderContestParticipation.user_id == user_id
                    )
                ).all()
            ),
            "states": {
                state.provider
                for state in db.session.scalars(
                    select(ActivitySyncState).where(
                        ActivitySyncState.user_id == user_id
                    )
                )
            },
        }


@pytest.mark.parametrize("method", ["get", "patch"])
def test_accounts_requires_jwt(client, method):
    response = getattr(client, method)(ACCOUNTS_URL)
    assert response.status_code == 401
    assert response.get_json()["message"]


def test_accounts_starts_empty_and_persists_trimmed_values(
    app, client, auth_headers, user_id
):
    response = client.get(ACCOUNTS_URL, headers=auth_headers)
    assert response.status_code == 200
    assert response.get_json() == {
        "luogu_uid": None,
        "atcoder_handle": None,
    }

    response = client.patch(
        ACCOUNTS_URL,
        headers=auth_headers,
        json={"luogu_uid": " 898989 ", "atcoder_handle": " voidname "},
    )
    assert response.status_code == 200
    assert response.get_json() == {
        "luogu_uid": "898989",
        "atcoder_handle": "voidname",
    }

    response = client.get(ACCOUNTS_URL, headers=auth_headers)
    assert response.get_json() == {
        "luogu_uid": "898989",
        "atcoder_handle": "voidname",
    }
    with app.app_context():
        user = db.session.get(User, user_id)
        assert user.luogu_uid == "898989"
        assert user.atcoder_handle == "voidname"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"unknown": "x"},
        [],
        "luogu_uid",
        {"luogu_uid": 898989},
        {"luogu_uid": "not-a-uid"},
        {"luogu_uid": "1" * 33},
        {"atcoder_handle": 123},
        {"atcoder_handle": "bad name"},
        {"atcoder_handle": "name/with/slash"},
        {"atcoder_handle": "a" * 65},
        {"luogu_uid": "898989", "atcoder_handle": "bad handle"},
    ],
)
def test_accounts_patch_rejects_invalid_payload(client, auth_headers, payload):
    response = client.patch(ACCOUNTS_URL, headers=auth_headers, json=payload)
    assert response.status_code == 400
    assert response.get_json()["message"]


def test_accounts_blank_and_null_clear_values(
    app, client, auth_headers, user_id
):
    client.patch(
        ACCOUNTS_URL,
        headers=auth_headers,
        json={"luogu_uid": "898989", "atcoder_handle": "voidname"},
    )

    response = client.patch(
        ACCOUNTS_URL,
        headers=auth_headers,
        json={"luogu_uid": "", "atcoder_handle": None},
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "luogu_uid": None,
        "atcoder_handle": None,
    }


def test_changing_luogu_account_clears_only_luogu_data(
    app, client, auth_headers, user_id
):
    _seed_source_rows(app, user_id)

    response = client.patch(
        ACCOUNTS_URL,
        headers=auth_headers,
        json={"luogu_uid": "123456"},
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "luogu_uid": "123456",
        "atcoder_handle": "voidname",
    }
    counts = _counts(app, user_id)
    assert counts["luogu_activities"] == 0
    assert counts["luogu_snapshots"] == 0
    assert counts["atcoder"] == 1
    assert counts["states"] == {"atcoder"}


def test_changing_atcoder_account_clears_only_atcoder_data(
    app, client, auth_headers, user_id
):
    _seed_source_rows(app, user_id)

    response = client.patch(
        ACCOUNTS_URL,
        headers=auth_headers,
        json={"atcoder_handle": "another_user"},
    )

    assert response.status_code == 200
    counts = _counts(app, user_id)
    assert counts["luogu_activities"] == 1
    assert counts["luogu_snapshots"] == 1
    assert counts["atcoder"] == 0
    assert counts["states"] == {"luogu"}


def test_setting_accounts_from_unset_clears_existing_source_data(
    app, client, auth_headers, user_id
):
    _seed_source_rows(app, user_id)
    with app.app_context():
        user = db.session.get(User, user_id)
        user.luogu_uid = None
        user.atcoder_handle = None
        db.session.commit()

    response = client.patch(
        ACCOUNTS_URL,
        headers=auth_headers,
        json={"luogu_uid": "898989", "atcoder_handle": "voidname"},
    )

    assert response.status_code == 200
    counts = _counts(app, user_id)
    assert counts == {
        "luogu_activities": 0,
        "luogu_snapshots": 0,
        "atcoder": 0,
        "states": set(),
    }


def test_unchanged_accounts_do_not_clear_existing_data(
    app, client, auth_headers, user_id
):
    _seed_source_rows(app, user_id)

    response = client.patch(
        ACCOUNTS_URL,
        headers=auth_headers,
        json={"luogu_uid": "898989", "atcoder_handle": "voidname"},
    )

    assert response.status_code == 200
    counts = _counts(app, user_id)
    assert counts["luogu_activities"] == 1
    assert counts["luogu_snapshots"] == 1
    assert counts["atcoder"] == 1
    assert counts["states"] == {"luogu", "atcoder"}
