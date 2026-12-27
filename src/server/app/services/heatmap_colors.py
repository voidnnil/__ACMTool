"""热力图自定义配色。"""

import re

from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models import User

_COLOR_FIELDS = ("low_color", "high_color")
_HEX_COLOR_PATTERN = re.compile(r"#[0-9A-Fa-f]{6}")


def get_heatmap_colors(user: User) -> dict[str, str | None]:
    return {
        "low_color": user.heatmap_low_color,
        "high_color": user.heatmap_high_color,
    }


def _normalize_color(field: str, raw_color: object) -> str:
    if (
        not isinstance(raw_color, str)
        or _HEX_COLOR_PATTERN.fullmatch(raw_color) is None
    ):
        raise ValueError(f"{field} 必须为 #RRGGBB 格式的颜色")
    return raw_color.lower()


def update_heatmap_colors(user: User, data: object) -> dict[str, str | None]:
    if not isinstance(data, dict):
        raise ValueError("请求体必须为 JSON 对象")

    if any(field not in data for field in _COLOR_FIELDS):
        raise ValueError("必须同时提供 low_color 和 high_color")

    low_color = data["low_color"]
    high_color = data["high_color"]
    if low_color is None and high_color is None:
        normalized_low_color = None
        normalized_high_color = None
    elif low_color is None or high_color is None:
        raise ValueError(
            "low_color 和 high_color 必须同时为 null 或同时为 #RRGGBB 颜色"
        )
    else:
        normalized_low_color = _normalize_color("low_color", low_color)
        normalized_high_color = _normalize_color("high_color", high_color)

    try:
        user.heatmap_low_color = normalized_low_color
        user.heatmap_high_color = normalized_high_color
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise

    return get_heatmap_colors(user)
