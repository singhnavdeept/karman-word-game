"""Simulation harness for calibrating Kármán scoring distributions across player archetypes.

Run with:
    uv run python -m app.scoring.simulate
"""

import random
import statistics
from datetime import date

from app.game.config_service import build_default_daily_config
from app.schemas import DailyRuleConfig
from app.scoring.base import ScoringContext, resolve_layer
from app.scoring.registry import get_scoring_engine


def simulate_population(
    *,
    num_players: int = 400,
    scoring_version: str = "scoring_v2",
    seed: int = 20261210,
) -> dict:
    rng = random.Random(seed)
    daily = build_default_daily_config(date(2026, 12, 10), scoring_version=scoring_version)
    cfg = DailyRuleConfig.model_validate(daily.config_json)
    engine = get_scoring_engine(scoring_version)

    # Archetype shares: 40% common/safe, 40% balanced, 12% creative/rare, 8% noisy/off-topic
    archetypes = (
        ["common"] * 40
        + ["balanced"] * 40
        + ["creative"] * 12
        + ["noisy"] * 8
    )

    altitudes: list[float] = []
    layers_count: dict[str, int] = {layer.name: 0 for layer in cfg.layers}

    for i in range(num_players):
        arch = archetypes[i % len(archetypes)]
        current_alt = 0.0
        prev_ans: str | None = None
        prev_list: list[str] = []

        for step_idx, prompt in enumerate(cfg.prompts):
            cands = prompt.candidates
            if arch == "common":
                picked = rng.choice(sorted(cands, key=lambda c: c.prior_likelihood, reverse=True)[:5])
                rarity = max(0.08, min(0.32, 1.0 - picked.prior_likelihood))
                chain_pct = rng.uniform(0.28, 0.72)
                rel_pct = rng.uniform(0.45, 0.85)
                is_valid = True
                time_ms = rng.randint(4000, 14000)
            elif arch == "balanced":
                picked = rng.choice(cands)
                rarity = max(0.18, min(0.75, 1.0 - picked.prior_likelihood + rng.uniform(-0.08, 0.10)))
                chain_pct = rng.uniform(0.32, 0.84)
                rel_pct = rng.uniform(0.40, 0.88)
                is_valid = True
                time_ms = rng.randint(5000, 18000)
            elif arch == "creative":
                picked = rng.choice(sorted(cands, key=lambda c: c.prior_likelihood)[:6])
                rarity = max(0.62, min(0.95, 1.0 - picked.prior_likelihood + rng.uniform(0.0, 0.08)))
                chain_pct = rng.uniform(0.48, 0.82)
                rel_pct = rng.uniform(0.55, 0.92)
                is_valid = True
                time_ms = rng.randint(4000, 13000)
            else:
                picked = rng.choice(cands)
                is_valid = rng.random() > 0.35
                rarity = rng.uniform(0.10, 0.45)
                chain_pct = rng.choice([rng.uniform(0.05, 0.22), rng.uniform(0.90, 0.99)])
                rel_pct = rng.uniform(0.12, 0.45)
                time_ms = rng.randint(12000, 24500)

            res = engine.score_step(
                ScoringContext(
                    raw_answer=picked.word,
                    normalized_answer=picked.word,
                    is_valid=is_valid,
                    validation_reason="simulated",
                    timed_out=False,
                    time_taken_ms=time_ms,
                    step_index=step_idx,
                    prompt=prompt,
                    previous_answer=prev_ans,
                    previous_answers=list(prev_list),
                    predicted_rarity=rarity,
                    chain_similarity=chain_pct,
                    prompt_relevance=rel_pct,
                    current_altitude_km=current_alt,
                    daily_config=cfg,
                )
            )
            current_alt = res.new_altitude_km
            if is_valid:
                prev_ans = picked.word
                prev_list.append(picked.word)

        altitudes.append(current_alt)
        layer = resolve_layer(current_alt, cfg.layers)
        layers_count[layer.name] += 1

    altitudes.sort()
    p50 = statistics.median(altitudes)
    p95 = altitudes[int(0.95 * (len(altitudes) - 1))]
    karman_pct = round(layers_count.get("Kármán Line", 0) / num_players, 4)

    return {
        "scoring_version": scoring_version,
        "num_players": num_players,
        "median_km": round(p50, 2),
        "p95_km": round(p95, 2),
        "mean_km": round(statistics.mean(altitudes), 2),
        "karman_rate": karman_pct,
        "layers": layers_count,
    }


if __name__ == "__main__":
    for ver in ("scoring_v1", "scoring_v2"):
        print(simulate_population(scoring_version=ver))
