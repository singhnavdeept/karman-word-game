from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class CandidateEntry(BaseModel):
    word: str
    prior_likelihood: float = Field(default=0.35, ge=0.01, le=0.99)


class PromptConfig(BaseModel):
    id: str
    prompt: str
    category: str = "general"
    hint: str = ""
    anchor_word: str = ""
    candidates: list[CandidateEntry] = Field(default_factory=list)


class LayerConfig(BaseModel):
    name: str
    min_km: float
    max_km: float
    rule_type: str
    rule_label: str
    rule_description: str
    rule_params: dict[str, Any] = Field(default_factory=dict)
    multiplier: float = 1.0
    emoji: str = "🟦"


class DailyRuleConfig(BaseModel):
    timer_seconds: int = 25
    burn_up_threshold: float = 0.28
    base_lift_km: float = 18.0
    max_step_lift_km: float = 28.0
    max_altitude_km: float = 120.0
    bonus_rules: dict[str, Any] = Field(
        default_factory=lambda: {
            "surprise_rarity_multiplier": 14.0,
            "max_step_bonus_km": 6.0,
            "min_surprise_gap": 0.05,
        }
    )
    prompts: list[PromptConfig]
    layers: list[LayerConfig]


class DailyConfigUpsert(BaseModel):
    day_date: date
    title: str
    scoring_version: str = "scoring_v1"
    config: DailyRuleConfig


class DailyConfigResponse(BaseModel):
    day_date: date
    title: str
    scoring_version: str
    config: DailyRuleConfig
    updated_at: datetime


class StartClimbRequest(BaseModel):
    device_id: str = Field(min_length=4, max_length=128)
    day_date: date | None = None


class SubmitAnswerRequest(BaseModel):
    device_id: str = Field(min_length=4, max_length=128)
    answer: str = Field(default="", max_length=120)
    day_date: date | None = None


class StepScoreView(BaseModel):
    step_index: int
    prompt_id: str
    prompt_text: str
    raw_answer: str
    normalized_answer: str
    time_taken_ms: int
    timed_out: bool
    is_valid: bool
    validation_reason: str
    predicted_rarity: float
    chain_similarity: float
    lift_km: float
    drag_km: float
    net_lift_km: float
    cumulative_altitude_km: float
    layer_name: str
    burned_up: bool
    reasons: list[str]
    scoring_version: str
    embedding_model: str = ""
    rarity_model: str = ""
    config_hash: str = ""


class ClimbStateResponse(BaseModel):
    climb_id: str
    player_id: str
    device_id: str
    handle: str | None = None
    day_date: date
    title: str
    status: str
    current_step: int
    total_steps: int
    timer_seconds: int
    seconds_remaining: float
    scoring_version: str
    current_altitude_km: float
    max_altitude_km: float = 120.0
    current_layer: LayerConfig
    layers: list[LayerConfig]
    current_prompt: PromptConfig | None
    steps: list[StepScoreView]
    result: "ClimbResultView | None" = None
    yesterday_bonus: "YesterdayBonusView | None" = None
    streak: "StreakView"


class ClimbResultView(BaseModel):
    climb_id: str
    day_date: date
    scoring_version: str
    embedding_model: str = ""
    rarity_model: str = ""
    config_hash: str = ""
    base_altitude_km: float
    midnight_bonus_km: float
    total_altitude_km: float
    layer_reached: str
    emoji_path: str
    share_text: str
    midnight_bonus_revealed: bool
    midnight_bonus_breakdown: dict[str, Any] = Field(default_factory=dict)


class YesterdayBonusView(BaseModel):
    day_date: date
    base_altitude_km: float
    midnight_bonus_km: float
    total_altitude_km: float
    layer_reached: str
    breakdown: dict[str, Any]


class StreakView(BaseModel):
    current_streak: int
    longest_streak: int
    last_completed_day: date | None = None


class AccountLinkRequest(BaseModel):
    device_id: str = Field(min_length=4, max_length=128)
    handle: str = Field(min_length=2, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$")
    email: str | None = None
    pin: str = Field(min_length=4, max_length=32)


class AccountRecoverRequest(BaseModel):
    device_id: str = Field(min_length=4, max_length=128)
    handle: str
    pin: str


class AccountResponse(BaseModel):
    player_id: str
    device_id: str
    handle: str | None
    email: str | None
    current_streak: int
    longest_streak: int


class ReplayRequest(BaseModel):
    day_date: date
    scoring_version: str


class ReplayResponse(BaseModel):
    day_date: date
    scoring_version: str
    climbs_rescored: int
    steps_rescored: int


class MidnightBonusRunResponse(BaseModel):
    day_date: date
    climbs_awarded: int
    total_bonus_km: float


class DailyMetricPoint(BaseModel):
    day_date: date
    daily_players: int
    completed_climbs: int
    completion_rate: float
    avg_altitude_km: float
    rarity_mae: float | None = None


class MetricsOverviewResponse(BaseModel):
    total_players: int
    total_climbs: int
    today_players: int
    today_completion_rate: float
    day_3_return_rate: float
    day_7_return_rate: float
    overall_rarity_mae: float | None
    overall_rarity_rmse: float | None
    daily_series: list[DailyMetricPoint]
    top_error_words: list[dict[str, Any]]
