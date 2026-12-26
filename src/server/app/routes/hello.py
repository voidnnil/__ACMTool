from flask import Blueprint

hello_bp = Blueprint("hello", __name__, url_prefix="/api")


@hello_bp.get("/hello")
def get_hello() -> dict[str, str]:
    return {"message": "Hello, World!"}
