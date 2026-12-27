from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    luogu_uid = db.Column(db.String(32), nullable=True)
    atcoder_handle = db.Column(db.String(64), nullable=True)
    heatmap_low_color = db.Column(db.String(7), nullable=True)
    heatmap_high_color = db.Column(db.String(7), nullable=True)
    deepseek_api_key = db.Column(db.String(255), nullable=True)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)
