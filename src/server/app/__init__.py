from flask import Flask

from .config import Config
from .extensions import db, migrate
from .routes import hello_bp


def create_app(config: dict[str, object] | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if config is not None:
        app.config.from_mapping(config)

    db.init_app(app)
    migrate.init_app(app, db)
    app.register_blueprint(hello_bp)

    return app
