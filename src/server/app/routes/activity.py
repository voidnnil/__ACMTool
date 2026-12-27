from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy.exc import OperationalError

from ..extensions import db
from ..services.activity import get_activity_heatmap
from ..services.activity_accounts import (
    get_activity_accounts,
    update_activity_accounts,
)
from ..services.heatmap_colors import get_heatmap_colors, update_heatmap_colors
from .auth import _current_user_or_error

activity_bp = Blueprint("activity", __name__, url_prefix="/api/activity")


@activity_bp.get("/heatmap")
@jwt_required()
def get_heatmap():
    user, error = _current_user_or_error()
    if error is not None:
        return error

    try:
        payload = get_activity_heatmap(
            user.id, request.args.get("from"), request.args.get("to")
        )
    except ValueError as error:
        return jsonify(message=str(error)), 400
    except OperationalError:
        db.session.rollback()
        return jsonify(message="数据库尚未初始化，请先运行数据库迁移"), 503

    return jsonify(payload), 200


@activity_bp.get("/colors")
@jwt_required()
def get_colors():
    user, error = _current_user_or_error()
    if error is not None:
        return error
    return jsonify(get_heatmap_colors(user)), 200


@activity_bp.patch("/colors")
@jwt_required()
def patch_colors():
    user, error = _current_user_or_error()
    if error is not None:
        return error

    try:
        colors = update_heatmap_colors(user, request.get_json(silent=True))
    except ValueError as error:
        return jsonify(message=str(error)), 400
    except OperationalError:
        db.session.rollback()
        return jsonify(message="数据库尚未初始化，请先运行数据库迁移"), 503

    return jsonify(colors), 200


@activity_bp.get("/accounts")
@jwt_required()
def get_accounts():
    user, error = _current_user_or_error()
    if error is not None:
        return error
    return jsonify(get_activity_accounts(user)), 200


@activity_bp.patch("/accounts")
@jwt_required()
def patch_accounts():
    user, error = _current_user_or_error()
    if error is not None:
        return error

    try:
        accounts = update_activity_accounts(user, request.get_json(silent=True))
    except ValueError as error:
        return jsonify(message=str(error)), 400
    except OperationalError:
        db.session.rollback()
        return jsonify(message="数据库尚未初始化，请先运行数据库迁移"), 503

    return jsonify(accounts), 200
