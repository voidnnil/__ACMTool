"""活动来源账号配置。"""

import re

from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models import User
from .activity_sync import clear_atcoder_account_data, clear_luogu_account_data

_ACCOUNT_FIELDS = ("luogu_uid", "atcoder_handle")
_LUOGU_UID_PATTERN = re.compile(r"[0-9]{1,32}")
_ATCODER_HANDLE_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,64}")


def get_activity_accounts(user: User) -> dict[str, str | None]:
    return {
        "luogu_uid": user.luogu_uid,
        "atcoder_handle": user.atcoder_handle,
    }


def _normalize_account_value(field: str, raw_value: object) -> str | None:
    if raw_value is None:
        return None
    if not isinstance(raw_value, str):
        raise ValueError(f"{field} 必须为字符串或 null")
    value = raw_value.strip()
    if not value:
        return None
    if field == "luogu_uid" and _LUOGU_UID_PATTERN.fullmatch(value) is None:
        raise ValueError("洛谷 UID 应为 1-32 位数字")
    if (
        field == "atcoder_handle"
        and _ATCODER_HANDLE_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(
            "AtCoder 用户名应为 1-64 位字母、数字、下划线、点或连字符"
        )
    return value


def update_activity_accounts(user: User, data: object) -> dict[str, str | None]:
    if not isinstance(data, dict):
        raise ValueError("请求体必须为 JSON 对象")

    present_fields = [field for field in _ACCOUNT_FIELDS if field in data]
    if not present_fields:
        raise ValueError("至少需要提供 luogu_uid 或 atcoder_handle")

    normalized_values = {
        field: _normalize_account_value(field, data[field])
        for field in present_fields
    }

    try:
        for field, new_value in normalized_values.items():
            if getattr(user, field) == new_value:
                continue
            if field == "luogu_uid":
                clear_luogu_account_data(user.id)
            else:
                clear_atcoder_account_data(user.id)
            setattr(user, field, new_value)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise

    return get_activity_accounts(user)
