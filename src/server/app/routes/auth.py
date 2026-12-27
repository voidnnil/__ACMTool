from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from ..extensions import db
from ..models import User

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _error_response(message: str, status_code: int):
    return jsonify(message=message), status_code


def _find_first_user() -> User | None:
    return db.session.scalar(select(User).order_by(User.id).limit(1))


def _current_user_or_error():
    try:
        user_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        return None, _error_response("认证令牌无效，请重新登录", 401)

    try:
        user = db.session.get(User, user_id)
    except OperationalError:
        db.session.rollback()
        return None, _error_response("数据库尚未初始化，请先运行数据库迁移", 503)

    if user is None:
        return None, _error_response("用户不存在，请重新登录", 401)
    return user, None


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error_response("请求体必须为 JSON 对象", 400)

    password = data.get("password")
    if not isinstance(password, str) or not password.strip():
        return _error_response("密码不能为空", 400)

    try:
        user = _find_first_user()
    except OperationalError:
        db.session.rollback()
        return _error_response(
            "数据库尚未初始化，请先运行 flask --app app db upgrade，"
            "再运行 python scripts/init_user.py 初始化用户",
            503,
        )

    if user is None:
        return _error_response("尚未初始化用户，请先运行 python scripts/init_user.py", 503)

    if not user.check_password(password):
        return _error_response("密码错误", 401)

    access_token = create_access_token(identity=str(user.id))
    return jsonify(access_token=access_token, username=user.username)


@auth_bp.get("/me")
@jwt_required()
def get_me():
    user, error = _current_user_or_error()
    if error is not None:
        return error
    return jsonify(username=user.username)


@auth_bp.patch("/me")
@jwt_required()
def update_me():
    user, error = _current_user_or_error()
    if error is not None:
        return error

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error_response("请求体必须为 JSON 对象", 400)

    has_username = "username" in data
    has_new_password = "new_password" in data
    if not has_username and not has_new_password:
        return _error_response("至少需要提供 username 或 new_password", 400)

    new_username = None
    if has_username:
        raw_username = data["username"]
        if not isinstance(raw_username, str) or not raw_username.strip():
            return _error_response("用户名不能为空", 400)
        new_username = raw_username.strip()

    new_password = None
    if has_new_password:
        raw_new_password = data["new_password"]
        if not isinstance(raw_new_password, str) or not raw_new_password.strip():
            return _error_response("新密码不能为空", 400)

        current_password = data.get("current_password")
        if not isinstance(current_password, str) or not current_password:
            return _error_response("修改密码需要提供当前密码", 400)
        if not user.check_password(current_password):
            return _error_response("当前密码不正确", 400)
        new_password = raw_new_password

    if new_username is not None:
        user.username = new_username
    if new_password is not None:
        user.set_password(new_password)
    db.session.commit()

    return jsonify(username=user.username), 200
