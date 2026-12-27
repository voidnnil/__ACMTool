"""重要日期标注。"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models import ImportantDate
from .activity import parse_activity_date

_EDITABLE_FIELDS = ("date", "name")
_NAME_MAX_LENGTH = 120


def _serialize_important_date(important_date: ImportantDate) -> dict:
    return {
        "id": important_date.id,
        "date": important_date.date.isoformat(),
        "name": important_date.name,
    }


def _parse_date(raw_date: object) -> date:
    if not isinstance(raw_date, str):
        raise ValueError("日期格式必须为 YYYY-MM-DD")
    return parse_activity_date(raw_date)


def _parse_name(raw_name: object) -> str:
    if not isinstance(raw_name, str):
        raise ValueError("name 必须为字符串")
    name = raw_name.strip()
    if not name:
        raise ValueError("name 不能为空")
    if len(name) > _NAME_MAX_LENGTH:
        raise ValueError(f"name 长度不能超过 {_NAME_MAX_LENGTH} 个字符")
    return name


def list_important_dates(user_id: int) -> list[dict]:
    important_dates = db.session.scalars(
        select(ImportantDate)
        .where(ImportantDate.user_id == user_id)
        .order_by(ImportantDate.date, ImportantDate.id)
    ).all()
    return [
        _serialize_important_date(important_date)
        for important_date in important_dates
    ]


def create_important_date(user_id: int, data: object) -> dict:
    if not isinstance(data, dict):
        raise ValueError("请求体必须为 JSON 对象")

    missing_fields = [field for field in _EDITABLE_FIELDS if field not in data]
    if missing_fields:
        raise ValueError(f"缺少必填字段：{', '.join(missing_fields)}")

    important_date = ImportantDate(
        user_id=user_id,
        date=_parse_date(data["date"]),
        name=_parse_name(data["name"]),
    )
    try:
        db.session.add(important_date)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise

    return _serialize_important_date(important_date)


def update_important_date(
    user_id: int, important_date_id: int, data: object
) -> dict | None:
    if not isinstance(data, dict):
        raise ValueError("请求体必须为 JSON 对象")

    provided_fields = [field for field in _EDITABLE_FIELDS if field in data]
    if not provided_fields:
        raise ValueError("至少需要提供 date 或 name")

    normalized_values = {
        field: (
            _parse_date(data[field]) if field == "date" else _parse_name(data[field])
        )
        for field in provided_fields
    }
    important_date = db.session.scalar(
        select(ImportantDate).where(
            ImportantDate.id == important_date_id,
            ImportantDate.user_id == user_id,
        )
    )
    if important_date is None:
        return None

    try:
        for field, value in normalized_values.items():
            setattr(important_date, field, value)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise

    return _serialize_important_date(important_date)


def delete_important_date(user_id: int, important_date_id: int) -> bool:
    important_date = db.session.scalar(
        select(ImportantDate).where(
            ImportantDate.id == important_date_id,
            ImportantDate.user_id == user_id,
        )
    )
    if important_date is None:
        return False

    try:
        db.session.delete(important_date)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise
    return True
