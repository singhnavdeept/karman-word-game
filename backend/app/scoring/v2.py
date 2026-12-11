from app.scoring.base import (
    ScoringContext,
    StepScoreResult,
    active_layers_up_to,
    banded_chain_score,
    evaluate_layer_rules,
    resolve_layer,
)


class ScoringEngineV2:
    """v2 Scoring (default): prediction-only geometric synergy with banded chain curve."""

    version = "scoring_v2"

    def score_step(self, ctx: ScoringContext) -> StepScoreResult:
        current_layer = resolve_layer(ctx.current_altitude_km, ctx.daily_config.layers)

        if ctx.timed_out or not ctx.is_valid:
            drag = 1.5 if not ctx.is_valid and not ctx.timed_out else 0.0
            new_alt = max(0.0, round(ctx.current_altitude_km - drag, 2))
            new_layer = resolve_layer(new_alt, ctx.daily_config.layers)
            reason = (
                "Timer expired (25s) — 0.0 km lift."
                if ctx.timed_out
                else f"Rejected: {ctx.validation_reason} (-{drag:.1f} km drag)"
            )
            return StepScoreResult(
                scoring_version=self.version,
                predicted_rarity=0.0,
                chain_similarity=0.0,
                lift_km=0.0,
                drag_km=drag,
                net_lift_km=round(new_alt - ctx.current_altitude_km, 2),
                new_altitude_km=new_alt,
                layer_name=new_layer.name,
                burned_up=False,
                reasons=[reason],
                breakdown={"timed_out": ctx.timed_out, "invalid": not ctx.is_valid},
            )

        cfg = ctx.daily_config
        chain_quality, echo_drag = banded_chain_score(ctx.chain_similarity)
        rarity_curve = max(0.02, ctx.predicted_rarity) ** 1.22
        synergy = rarity_curve * (0.42 + 0.63 * chain_quality)
        base_component = cfg.base_lift_km * (0.06 + 1.25 * synergy)
        prompt_component = cfg.base_lift_km * (0.06 + 0.14 * ctx.predicted_rarity) * ctx.prompt_relevance

        reached = active_layers_up_to(ctx.current_altitude_km, cfg.layers)
        layer_bonus, layer_drag, burned_up, layer_reasons = evaluate_layer_rules(ctx, reached)

        total_lift = min(
            cfg.max_step_lift_km,
            round((base_component + prompt_component) * current_layer.multiplier + layer_bonus, 2),
        )
        total_drag = round(layer_drag + echo_drag, 2)
        new_alt = min(
            cfg.max_altitude_km,
            max(0.0, round(ctx.current_altitude_km + total_lift - total_drag, 2)),
        )
        actual_net = round(new_alt - ctx.current_altitude_km, 2)
        new_layer = resolve_layer(new_alt, cfg.layers)

        reasons = [
            f"Rarity {ctx.predicted_rarity:.2f} x Banded chain {chain_quality:.2f} -> +{base_component:.1f} km",
            f"Prompt fit {ctx.prompt_relevance:.2f} -> +{prompt_component:.1f} km",
        ]
        if echo_drag > 0:
            reasons.append(f"Near-duplicate echo ({ctx.chain_similarity:.2f}) -> -{echo_drag:.1f} km drag")
        reasons.extend(layer_reasons)
        if new_alt >= cfg.max_altitude_km:
            reasons.append(f"Reached orbital ceiling ({cfg.max_altitude_km:.0f} km max)")

        return StepScoreResult(
            scoring_version=self.version,
            predicted_rarity=round(ctx.predicted_rarity, 4),
            chain_similarity=round(ctx.chain_similarity, 4),
            lift_km=total_lift,
            drag_km=total_drag,
            net_lift_km=actual_net,
            new_altitude_km=new_alt,
            layer_name=new_layer.name,
            burned_up=burned_up,
            reasons=reasons,
            breakdown={
                "synergy": round(synergy, 4),
                "chain_quality": chain_quality,
                "echo_drag": echo_drag,
                "base_component": round(base_component, 2),
                "prompt_component": round(prompt_component, 2),
                "layer_bonus": round(layer_bonus, 2),
                "layer_drag": round(layer_drag, 2),
            },
        )
