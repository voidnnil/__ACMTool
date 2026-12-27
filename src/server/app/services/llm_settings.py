"""DeepSeek 用户配置。"""

from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from .llm import DEEPSEEK_MODEL

_API_KEY_MAX_LENGTH = 255


def get_llm_settings(user) -> dict:
    return {
        "has_api_key": bool(user.deepseek_api_key),
        "model": DEEPSEEK_MODEL,
    }


def update_llm_settings(user, data: object) -> dict:
    if not isinstance(data, dict):
        raise ValueError("请求体必须为 JSON 对象")
    if "api_key" not in data:
        raise ValueError("缺少必填字段：api_key")

    raw_api_key = data["api_key"]
    if raw_api_key is None:
        api_key = None
    elif isinstance(raw_api_key, str):
        api_key = raw_api_key.strip()
        if not api_key:
            raise ValueError("API Key 不能为空")
        if len(api_key) > _API_KEY_MAX_LENGTH:
            raise ValueError(
                f"API Key 长度不能超过 {_API_KEY_MAX_LENGTH} 个字符"
            )
    else:
        raise ValueError("api_key 必须为字符串或 null")

    try:
        user.deepseek_api_key = api_key
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return get_llm_settings(user)
