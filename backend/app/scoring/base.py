from dataclasses import dataclass, field
from typing import Any, Protocol

from app.schemas import DailyRuleConfig, LayerConfig, PromptConfig


@dataclass(frozen=True)
class ScoringContext:
    raw_answer: str
    normalized_answer: str
    is_valid: bool
    validation_reason: str
    timed_out: bool
    time_taken_ms: int
    step_index: int
    prompt: PromptConfig
    previous_answer: str | None
    previous_answers: list[str]
    predicted_rarity: float
    chain_similarity: float  # Calibrated per-prompt percentile in [0, 1]
    prompt_relevance: float  # Calibrated per-prompt centroid percentile in [0, 1]
    current_altitude_km: float
    daily_config: DailyRuleConfig
    embedding_model: str = ""
    rarity_model: str = ""
    config_hash: str = ""


@dataclass(frozen=True)
class StepScoreResult:
    scoring_version: str
    predicted_rarity: float
    chain_similarity: float
    lift_km: float
    drag_km: float
    net_lift_km: float
    new_altitude_km: float
    layer_name: str
    burned_up: bool
    reasons: list[str] = field(default_factory=list)
    breakdown: dict[str, Any] = field(default_factory=dict)


class ScoringEngine(Protocol):
    version: str

    def score_step(self, ctx: ScoringContext) -> StepScoreResult:
        ...


def banded_chain_score(chain_percentile: float) -> tuple[float, float]:
    """Banded chain curve: low similarity stalls, mid-to-high peaks, near-duplicate drags.

    Returns (chain_quality in [0, 1], echo_drag_km >= 0).
    """
    p = max(0.0, min(1.0, chain_percentile))
    if p < 0.25:
        # Unconnected / weak stall
        return round(0.10 + (p / 0.25) * 0.25, 4), 0.0
    if p <= 0.85:
        # Sweet-spot climb band: peaks smoothly at ~0.68 -> 1.0
        dist_from_peak = abs(p - 0.65) / 0.40
        quality = max(0.45, 1.0 - 0.35 * (dist_from_peak**2))
        return round(quality, 4), 0.0
    # Near-duplicate / echo zone (> 0.85): tapers lift down and adds echo drag
    excess = (p - 0.85) / 0.15
    quality = max(0.25, 0.72 - 0.47 * excess)
    echo_drag = round(1.0 + 2.5 * excess, 2)
    return round(quality, 4), echo_drag


def resolve_layer(altitude_km: float, layers: list[LayerConfig]) -> LayerConfig:
    sorted_layers = sorted(layers, key=lambda layer: layer.min_km)
    selected = sorted_layers[0]
    for layer in sorted_layers:
        if altitude_km >= layer.min_km:
            selected = layer
    return selected


def active_layers_up_to(altitude_km: float, layers: list[LayerConfig]) -> list[LayerConfig]:
    """Sky layers stack rules as the player ascends: each reached layer adds its rule."""
    sorted_layers = sorted(layers, key=lambda layer: layer.min_km)
    return [layer for layer in sorted_layers if altitude_km >= layer.min_km] or [sorted_layers[0]]


def evaluate_layer_rules(
    ctx: ScoringContext,
    reached_layers: list[LayerConfig],
) -> tuple[float, float, bool, list[str]]:
    """Evaluate all configured rules for layers reached so far.

    Returns (bonus_lift_km, extra_drag_km, burned_up, reasons).
    """
    bonus_lift = 0.0
    extra_drag = 0.0
    burned_up = False
    reasons: list[str] = []

    for layer in reached_layers:
        params = layer.rule_params or {}
        rtype = layer.rule_type

        if rtype == "baseline":
            continue

        if rtype == "min_chain_similarity":
            min_sim = float(params.get("min_similarity", 0.25))
            penalty = float(params.get("drag_km", 2.5))
            if ctx.chain_similarity < min_sim:
                extra_drag += penalty
                reasons.append(
                    f"{layer.name}: chain link {ctx.chain_similarity:.2f} < {min_sim:.2f} (-{penalty:.1f} km drag)"
                )

        elif rtype == "burn_up":
            threshold = float(params.get("burn_up_threshold", ctx.daily_config.burn_up_threshold))
            penalty = float(params.get("burn_drag_km", 4.5))
            if ctx.predicted_rarity < threshold:
                burned_up = True
                extra_drag += penalty
                reasons.append(
                    f"{layer.name}: too common ({ctx.predicted_rarity:.2f} < {threshold:.2f}) — thermal burn-up (-{penalty:.1f} km)"
                )

        elif rtype == "thin_air_precision":
            min_rarity = float(params.get("min_rarity", 0.42))
            max_echo = float(params.get("max_echo_similarity", 0.90))
            penalty = float(params.get("drag_km", 2.5))
            if ctx.predicted_rarity < min_rarity or ctx.chain_similarity > max_echo:
                extra_drag += penalty
                reasons.append(
                    f"{layer.name}: thin air demands rare, non-echo link (-{penalty:.1f} km drag)"
                )

        elif rtype == "escape_velocity":
            min_rarity = float(params.get("min_rarity", 0.55))
            min_sim = float(params.get("min_similarity", 0.35))
            esc_bonus = float(params.get("escape_bonus_km", 3.5))
            if ctx.predicted_rarity >= min_rarity and ctx.chain_similarity >= min_sim:
                bonus_lift += esc_bonus
                reasons.append(f"{layer.name}: escape velocity surge (+{esc_bonus:.1f} km)")

    return bonus_lift, extra_drag, burned_up, reasons
