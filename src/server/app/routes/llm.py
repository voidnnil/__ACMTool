"""LLM 配置与聊天接口。"""

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy.exc import OperationalError

from ..extensions import db
from ..services import llm as llm_service
from ..services import llm_settings as llm_settings_service
from .auth import _current_user_or_error

llm_bp = Blueprint("llm", __name__, url_prefix="/api/llm")

_DATABASE_NOT_READY_MESSAGE = "数据库尚未初始化，请先运行数据库迁移"


def _database_not_ready_response():
    db.session.rollback()
    return jsonify(message=_DATABASE_NOT_READY_MESSAGE), 503


@llm_bp.get("/settings")
@jwt_required()
def get_llm_settings():
    user, error = _current_user_or_error()
    if error is not None:
        return error

    try:
        settings = llm_settings_service.get_llm_settings(user)
    except OperationalError:
        return _database_not_ready_response()
    return jsonify(settings), 200


@llm_bp.patch("/settings")
@jwt_required()
def update_llm_settings():
    user, error = _current_user_or_error()
    if error is not None:
        return error

    try:
        settings = llm_settings_service.update_llm_settings(
            user, request.get_json(silent=True)
        )
    except ValueError as error:
        return jsonify(message=str(error)), 400
    except OperationalError:
        return _database_not_ready_response()
    return jsonify(settings), 200


@llm_bp.post("/chat")
@jwt_required()
def chat_with_llm():
    user, error = _current_user_or_error()
    if error is not None:
        return error

    try:
        payload = llm_service.chat(
            user.id,
            user.username,
            user.deepseek_api_key,
            request.get_json(silent=True),
        )
    except llm_service.LLMRequestError as error:
        return jsonify(message=str(error)), 400
    except llm_service.LLMServiceError as error:
        return jsonify(message=str(error)), 502
    except OperationalError:
        return _database_not_ready_response()
    return jsonify(payload), 200
