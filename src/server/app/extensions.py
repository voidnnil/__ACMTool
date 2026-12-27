from flask import jsonify
from flask_jwt_extended import JWTManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()


@jwt.unauthorized_loader
def handle_missing_token(reason: str):
    return jsonify(message="未提供认证令牌，请先登录"), 401


@jwt.invalid_token_loader
def handle_invalid_token(reason: str):
    return jsonify(message="认证令牌无效，请重新登录"), 401


@jwt.expired_token_loader
def handle_expired_token(jwt_header: dict, jwt_payload: dict):
    return jsonify(message="认证令牌已过期，请重新登录"), 401
