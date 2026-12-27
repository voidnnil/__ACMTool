from ..extensions import db


class ImportantDate(db.Model):
    __tablename__ = "important_dates"
    __table_args__ = (
        db.Index("ix_important_dates_user_id_date", "user_id", "date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    date = db.Column(db.Date, nullable=False)
    name = db.Column(db.String(120), nullable=False)
