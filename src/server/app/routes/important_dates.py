"""重要日期标注接口。"""

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy.exc import OperationalError

from ..extensions import db
from ..services import important_dates as important_dates_service
from .auth import _current_user_or_error

important_dates_bp = Blueprint(
    "important_dates", __name__, url_prefix="/api/important-dates"
)

_DATABASE_NOT_READY_MESSAGE = "数据库尚未初始化，请先运行数据库迁移"


def _database_not_ready_response():
    db.session.rollback()
    return jsonify(message=_DATABASE_NOT_READY_MESSAGE), 503


@important_dates_bp.get("")
@jwt_required()
def list_important_dates():
    user, error = _current_user_or_error()
    if error is not None:
        return error

    try:
        important_dates = important_dates_service.list_important_dates(user.id)
    except OperationalError:
        return _database_not_ready_response()

    return jsonify(important_dates=important_dates), 200


@important_dates_bp.post("")
@jwt_required()
def create_important_date():
    user, error = _current_user_or_error()
    if error is not None:
        return error

    try:
        important_date = important_dates_service.create_important_date(
            user.id, request.get_json(silent=True)
        )
    except ValueError as error:
        return jsonify(message=str(error)), 400
    except OperationalError:
        return _database_not_ready_response()

    return jsonify(important_date), 201


@important_dates_bp.patch("/<int:important_date_id>")
@jwt_required()
def update_important_date(important_date_id: int):
    user, error = _current_user_or_error()
    if error is not None:
        return error

    try:
        important_date = important_dates_service.update_important_date(
            user.id, important_date_id, request.get_json(silent=True)
        )
    except ValueError as error:
        return jsonify(message=str(error)), 400
    except OperationalError:
        return _database_not_ready_response()

    if important_date is None:
        return jsonify(message="重要日期不存在"), 404
    return jsonify(important_date), 200


@important_dates_bp.delete("/<int:important_date_id>")
@jwt_required()
def delete_important_date(important_date_id: int):
    user, error = _current_user_or_error()
    if error is not None:
        return error

    try:
        deleted = important_dates_service.delete_important_date(
            user.id, important_date_id
        )
    except OperationalError:
        return _database_not_ready_response()

    if not deleted:
        return jsonify(message="重要日期不存在"), 404
    return "", 204
