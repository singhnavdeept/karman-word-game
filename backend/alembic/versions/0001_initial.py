"""Initial Kármán schema with pgvector extension."""

import pgvector.sqlalchemy
import sqlalchemy as sa

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "players",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("device_id", sa.String(128), nullable=False, unique=True),
        sa.Column("handle", sa.String(64), nullable=True, unique=True),
        sa.Column("email", sa.String(255), nullable=True, unique=True),
        sa.Column("pin_hash", sa.String(128), nullable=True),
        sa.Column("current_streak", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("longest_streak", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_completed_day", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_players_device_id", "players", ["device_id"])

    op.create_table(
        "daily_configs",
        sa.Column("day_date", sa.Date(), primary_key=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("scoring_version", sa.String(32), nullable=False),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "climbs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("player_id", sa.String(36), sa.ForeignKey("players.id"), nullable=False),
        sa.Column("day_date", sa.Date(), sa.ForeignKey("daily_configs.day_date"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("current_step", sa.Integer(), nullable=False),
        sa.Column("step_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active_scoring_version", sa.String(32), nullable=False),
        sa.UniqueConstraint("player_id", "day_date", name="uq_climb_player_day"),
    )

    op.create_table(
        "raw_answers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("climb_id", sa.String(36), sa.ForeignKey("climbs.id"), nullable=False),
        sa.Column("player_id", sa.String(36), sa.ForeignKey("players.id"), nullable=False),
        sa.Column("day_date", sa.Date(), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("prompt_id", sa.String(64), nullable=False),
        sa.Column("raw_answer", sa.Text(), nullable=False),
        sa.Column("normalized_answer", sa.String(120), nullable=False),
        sa.Column("time_taken_ms", sa.Integer(), nullable=False),
        sa.Column("timed_out", sa.Boolean(), nullable=False),
        sa.Column("is_valid", sa.Boolean(), nullable=False),
        sa.Column("validation_reason", sa.String(255), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("climb_id", "step_index", name="uq_raw_answer_climb_step"),
    )

    emb_type = (
        pgvector.sqlalchemy.Vector(384)
        if bind.dialect.name == "postgresql"
        else sa.Text()
    )
    op.create_table(
        "answer_embeddings",
        sa.Column("normalized_answer", sa.String(120), primary_key=True),
        sa.Column("model_name", sa.String(120), nullable=False),
        sa.Column("embedding", emb_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "computed_step_scores",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("raw_answer_id", sa.String(36), sa.ForeignKey("raw_answers.id"), nullable=False),
        sa.Column("climb_id", sa.String(36), sa.ForeignKey("climbs.id"), nullable=False),
        sa.Column("day_date", sa.Date(), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("scoring_version", sa.String(32), nullable=False),
        sa.Column("predicted_rarity", sa.Float(), nullable=False),
        sa.Column("chain_similarity", sa.Float(), nullable=False),
        sa.Column("lift_km", sa.Float(), nullable=False),
        sa.Column("drag_km", sa.Float(), nullable=False),
        sa.Column("net_lift_km", sa.Float(), nullable=False),
        sa.Column("cumulative_altitude_km", sa.Float(), nullable=False),
        sa.Column("layer_name", sa.String(48), nullable=False),
        sa.Column("burned_up", sa.Boolean(), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("breakdown", sa.JSON(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("raw_answer_id", "scoring_version", name="uq_step_score_version"),
    )

    op.create_table(
        "climb_results",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("climb_id", sa.String(36), sa.ForeignKey("climbs.id"), nullable=False),
        sa.Column("player_id", sa.String(36), sa.ForeignKey("players.id"), nullable=False),
        sa.Column("day_date", sa.Date(), nullable=False),
        sa.Column("scoring_version", sa.String(32), nullable=False),
        sa.Column("base_altitude_km", sa.Float(), nullable=False),
        sa.Column("midnight_bonus_km", sa.Float(), nullable=False),
        sa.Column("total_altitude_km", sa.Float(), nullable=False),
        sa.Column("layer_reached", sa.String(48), nullable=False),
        sa.Column("emoji_path", sa.String(128), nullable=False),
        sa.Column("midnight_bonus_revealed", sa.Boolean(), nullable=False),
        sa.Column("midnight_bonus_breakdown", sa.JSON(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("climb_id", "scoring_version", name="uq_climb_result_version"),
    )

    op.create_table(
        "rarity_observations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("day_date", sa.Date(), nullable=False),
        sa.Column("prompt_id", sa.String(64), nullable=False),
        sa.Column("normalized_answer", sa.String(120), nullable=False),
        sa.Column("predicted_rarity", sa.Float(), nullable=False),
        sa.Column("actual_count", sa.Integer(), nullable=False),
        sa.Column("total_submissions", sa.Integer(), nullable=False),
        sa.Column("actual_rarity", sa.Float(), nullable=False),
        sa.Column("abs_error", sa.Float(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("day_date", "prompt_id", "normalized_answer", name="uq_rarity_obs"),
    )

    op.create_table(
        "event_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("event_logs")
    op.drop_table("rarity_observations")
    op.drop_table("climb_results")
    op.drop_table("computed_step_scores")
    op.drop_table("answer_embeddings")
    op.drop_table("raw_answers")
    op.drop_table("climbs")
    op.drop_table("daily_configs")
    op.drop_table("players")
