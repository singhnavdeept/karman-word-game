import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, VectorType


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Player(Base):
    __tablename__ = "players"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    device_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    handle: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    pin_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    current_streak: Mapped[int] = mapped_column(Integer, default=0)
    longest_streak: Mapped[int] = mapped_column(Integer, default=0)
    last_completed_day: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    climbs: Mapped[list["Climb"]] = relationship(back_populates="player")


class DailyConfig(Base):
    __tablename__ = "daily_configs"

    day_date: Mapped[date] = mapped_column(Date, primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    scoring_version: Mapped[str] = mapped_column(String(32), default="scoring_v1")
    config_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class Climb(Base):
    __tablename__ = "climbs"
    __table_args__ = (UniqueConstraint("player_id", "day_date", name="uq_climb_player_day"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id"), index=True)
    day_date: Mapped[date] = mapped_column(ForeignKey("daily_configs.day_date"), index=True)
    status: Mapped[str] = mapped_column(String(24), default="in_progress")
    current_step: Mapped[int] = mapped_column(Integer, default=0)
    step_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active_scoring_version: Mapped[str] = mapped_column(String(32), default="scoring_v1")

    player: Mapped["Player"] = relationship(back_populates="climbs")
    raw_answers: Mapped[list["RawAnswer"]] = relationship(
        back_populates="climb", order_by="RawAnswer.step_index"
    )


class RawAnswer(Base):
    """Immutable raw fact record. Scores are always derived from these records."""

    __tablename__ = "raw_answers"
    __table_args__ = (UniqueConstraint("climb_id", "step_index", name="uq_raw_answer_climb_step"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    climb_id: Mapped[str] = mapped_column(ForeignKey("climbs.id"), index=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id"), index=True)
    day_date: Mapped[date] = mapped_column(Date, index=True)
    step_index: Mapped[int] = mapped_column(Integer)
    prompt_id: Mapped[str] = mapped_column(String(64))
    raw_answer: Mapped[str] = mapped_column(Text)
    normalized_answer: Mapped[str] = mapped_column(String(120), index=True)
    time_taken_ms: Mapped[int] = mapped_column(Integer)
    timed_out: Mapped[bool] = mapped_column(Boolean, default=False)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True)
    validation_reason: Mapped[str] = mapped_column(String(255), default="accepted")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    climb: Mapped["Climb"] = relationship(back_populates="raw_answers")


class AnswerEmbedding(Base):
    __tablename__ = "answer_embeddings"

    normalized_answer: Mapped[str] = mapped_column(String(120), primary_key=True)
    model_name: Mapped[str] = mapped_column(String(120))
    embedding: Mapped[list[float]] = mapped_column(VectorType(384))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ComputedStepScore(Base):
    __tablename__ = "computed_step_scores"
    __table_args__ = (
        UniqueConstraint("raw_answer_id", "scoring_version", name="uq_step_score_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    raw_answer_id: Mapped[str] = mapped_column(ForeignKey("raw_answers.id"), index=True)
    climb_id: Mapped[str] = mapped_column(ForeignKey("climbs.id"), index=True)
    day_date: Mapped[date] = mapped_column(Date, index=True)
    step_index: Mapped[int] = mapped_column(Integer)
    scoring_version: Mapped[str] = mapped_column(String(32), index=True)
    embedding_model: Mapped[str] = mapped_column(String(120), default="")
    rarity_model: Mapped[str] = mapped_column(String(120), default="")
    config_hash: Mapped[str] = mapped_column(String(32), default="")
    predicted_rarity: Mapped[float] = mapped_column(Float)
    chain_similarity: Mapped[float] = mapped_column(Float)
    lift_km: Mapped[float] = mapped_column(Float)
    drag_km: Mapped[float] = mapped_column(Float)
    net_lift_km: Mapped[float] = mapped_column(Float)
    cumulative_altitude_km: Mapped[float] = mapped_column(Float)
    layer_name: Mapped[str] = mapped_column(String(48))
    burned_up: Mapped[bool] = mapped_column(Boolean, default=False)
    reasons: Mapped[list] = mapped_column(JSON)
    breakdown: Mapped[dict] = mapped_column(JSON)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ClimbResult(Base):
    __tablename__ = "climb_results"
    __table_args__ = (
        UniqueConstraint("climb_id", "scoring_version", name="uq_climb_result_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    climb_id: Mapped[str] = mapped_column(ForeignKey("climbs.id"), index=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id"), index=True)
    day_date: Mapped[date] = mapped_column(Date, index=True)
    scoring_version: Mapped[str] = mapped_column(String(32), index=True)
    embedding_model: Mapped[str] = mapped_column(String(120), default="")
    rarity_model: Mapped[str] = mapped_column(String(120), default="")
    config_hash: Mapped[str] = mapped_column(String(32), default="")
    base_altitude_km: Mapped[float] = mapped_column(Float)
    midnight_bonus_km: Mapped[float] = mapped_column(Float, default=0.0)
    total_altitude_km: Mapped[float] = mapped_column(Float)
    layer_reached: Mapped[str] = mapped_column(String(48))
    emoji_path: Mapped[str] = mapped_column(String(128))
    midnight_bonus_revealed: Mapped[bool] = mapped_column(Boolean, default=False)
    midnight_bonus_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RarityObservation(Base):
    __tablename__ = "rarity_observations"
    __table_args__ = (
        UniqueConstraint("day_date", "prompt_id", "normalized_answer", name="uq_rarity_obs"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    day_date: Mapped[date] = mapped_column(Date, index=True)
    prompt_id: Mapped[str] = mapped_column(String(64), index=True)
    normalized_answer: Mapped[str] = mapped_column(String(120), index=True)
    predicted_rarity: Mapped[float] = mapped_column(Float)
    actual_count: Mapped[int] = mapped_column(Integer, default=1)
    total_submissions: Mapped[int] = mapped_column(Integer, default=1)
    actual_rarity: Mapped[float] = mapped_column(Float, default=1.0)
    abs_error: Mapped[float] = mapped_column(Float, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EventLog(Base):
    __tablename__ = "event_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
