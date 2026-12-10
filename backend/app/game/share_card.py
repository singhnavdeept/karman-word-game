from datetime import date

from app.schemas import LayerConfig, StepScoreView
from app.scoring.base import resolve_layer


def build_emoji_path(steps: list[StepScoreView], layers: list[LayerConfig]) -> str:
    tokens: list[str] = []
    for step in steps:
        if step.timed_out:
            tokens.append("⏱️")
        elif not step.is_valid:
            tokens.append("💨")
        elif step.burned_up:
            tokens.append("🔥")
        elif step.net_lift_km >= 20.0:
            tokens.append("🚀")
        else:
            layer = resolve_layer(step.cumulative_altitude_km, layers)
            tokens.append(layer.emoji)
    return "".join(tokens)


def format_share_text(
    *,
    day_date: date,
    total_altitude_km: float,
    layer_reached: str,
    emoji_path: str,
    streak: int,
    midnight_bonus_km: float = 0.0,
) -> str:
    bonus_line = f" (+{midnight_bonus_km:.1f} km midnight bonus)" if midnight_bonus_km > 0 else ""
    return (
        f"KÁRMÁN · {day_date.isoformat()}\n"
        f"{total_altitude_km:.1f} km — {layer_reached}{bonus_line}\n"
        f"{emoji_path}\n"
        f"Streak: {streak}d"
    )
