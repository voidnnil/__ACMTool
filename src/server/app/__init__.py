import os

from flask import Flask

from . import models  # noqa: F401  导入模型以注册元数据，供迁移使用
from .config import Config
from .extensions import db, jwt, migrate
from .routes import activity_bp, auth_bp, hello_bp, important_dates_bp, llm_bp


def create_app(config: dict[str, object] | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if config is not None:
        app.config.from_mapping(config)

    if "JWT_SECRET_KEY" not in (config or {}):
        app.config["JWT_SECRET_KEY"] = (
            os.getenv("JWT_SECRET_KEY") or app.config["SECRET_KEY"]
        )

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    app.register_blueprint(hello_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(activity_bp)
    app.register_blueprint(important_dates_bp)
    app.register_blueprint(llm_bp)

    return app
