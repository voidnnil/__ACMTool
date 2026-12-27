from ..extensions import db

DIFFICULTY_KEYS = (
    "unknown",
    "red",
    "orange",
    "yellow",
    "green",
    "cyan",
    "blue",
    "purple",
    "black",
)
CONTEST_SERIES_KEYS = ("abc", "arc", "agc")
SYNC_PROVIDER_KEYS = ("luogu", "atcoder")


def _in_constraint(column_name: str, allowed_values: tuple[str, ...]) -> str:
    quoted_values = ", ".join(f"'{value}'" for value in allowed_values)
    return f"{column_name} IN ({quoted_values})"


class LuoguPassedProblem(db.Model):
    __tablename__ = "luogu_passed_problems"
    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "problem_id",
            name="uq_luogu_passed_problems_user_id_problem_id",
        ),
        db.Index(
            "ix_luogu_passed_problems_user_id_first_passed_at",
            "user_id",
            "first_passed_at",
        ),
        db.CheckConstraint(
            _in_constraint("difficulty_key", DIFFICULTY_KEYS),
            name="ck_luogu_passed_problems_difficulty_key",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    problem_id = db.Column(db.String(64), nullable=False)
    difficulty_key = db.Column(db.String(16), nullable=False)
    first_passed_at = db.Column(db.DateTime(), nullable=False)


class LuoguPracticeSnapshot(db.Model):
    __tablename__ = "luogu_practice_snapshots"
    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "problem_id",
            name="uq_luogu_practice_snapshots_user_id_problem_id",
        ),
        db.CheckConstraint(
            _in_constraint("difficulty_key", DIFFICULTY_KEYS),
            name="ck_luogu_practice_snapshots_difficulty_key",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    problem_id = db.Column(db.String(64), nullable=False)
    difficulty_key = db.Column(db.String(16), nullable=False)
    first_seen_at = db.Column(db.DateTime(), nullable=False)


class ActivitySyncState(db.Model):
    __tablename__ = "activity_sync_states"
    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "provider",
            name="uq_activity_sync_states_user_id_provider",
        ),
        db.CheckConstraint(
            _in_constraint("provider", SYNC_PROVIDER_KEYS),
            name="ck_activity_sync_states_provider",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    provider = db.Column(db.String(16), nullable=False)
    account = db.Column(db.String(64), nullable=False)
    last_synced_at = db.Column(db.DateTime(), nullable=False)


class AtCoderContestParticipation(db.Model):
    __tablename__ = "atcoder_contest_participations"
    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "contest_id",
            name="uq_atcoder_contest_participations_user_id_contest_id",
        ),
        db.Index(
            "ix_atcoder_contest_participations_user_id_started_at",
            "user_id",
            "started_at",
        ),
        db.CheckConstraint(
            _in_constraint("contest_series", CONTEST_SERIES_KEYS),
            name="ck_atcoder_contest_participations_contest_series",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    contest_id = db.Column(db.String(64), nullable=False)
    contest_name = db.Column(db.String(200), nullable=False)
    contest_series = db.Column(db.String(8), nullable=False)
    started_at = db.Column(db.DateTime(), nullable=False)
    rating_before = db.Column(db.Integer(), nullable=True)
    rating_after = db.Column(db.Integer(), nullable=True)
