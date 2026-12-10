from app.scoring.base import (
    ScoringContext,
    StepScoreResult,
    active_layers_up_to,
    evaluate_layer_rules,
    resolve_layer,
)


class ScoringEngineV1:
    """v1 Scoring (legacy): additive rarity + chain lift, prediction-only (no live crowd drag)."""

    version = "scoring_v1"

    def score_step(self, ctx: ScoringContext) -> StepScoreResult:
        current_layer = resolve_layer(ctx.current_altitude_km, ctx.daily_config.layers)

        if ctx.timed_out:
            return StepScoreResult(
                scoring_version=self.version,
                predicted_rarity=0.0,
                chain_similarity=0.0,
                lift_km=0.0,
                drag_km=0.0,
                net_lift_km=0.0,
                new_altitude_km=round(ctx.current_altitude_km, 2),
                layer_name=current_layer.name,
                burned_up=False,
                reasons=["Timer expired (25s) — 0.0 km lift."],
                breakdown={"timed_out": True},
            )

        if not ctx.is_valid:
            drag = 2.0
            new_alt = max(0.0, round(ctx.current_altitude_km - drag, 2))
            new_layer = resolve_layer(new_alt, ctx.daily_config.layers)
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
                reasons=[f"Rejected: {ctx.validation_reason} (-{drag:.1f} km drag)"],
                breakdown={"invalid": True, "validation_reason": ctx.validation_reason},
            )

        cfg = ctx.daily_config
        rarity_lift = cfg.base_lift_km * (0.28 + 0.72 * ctx.predicted_rarity)
        chain_lift = cfg.base_lift_km * 0.42 * ctx.chain_similarity
        relevance_lift = cfg.base_lift_km * 0.14 * ctx.prompt_relevance

        speed_bonus = 0.0
        if ctx.time_taken_ms <= 10_000:
            speed_bonus = round(1.0 * (1.0 - ctx.time_taken_ms / 10_000), 2)

        raw_lift = (rarity_lift + chain_lift + relevance_lift + speed_bonus) * current_layer.multiplier

        reached = active_layers_up_to(ctx.current_altitude_km, cfg.layers)
        layer_bonus, layer_drag, burned_up, layer_reasons = evaluate_layer_rules(ctx, reached)

        total_lift = min(cfg.max_step_lift_km, round(raw_lift + layer_bonus, 2))
        total_drag = round(layer_drag, 2)
        net_lift = round(total_lift - total_drag, 2)

        new_alt = min(cfg.max_altitude_km, max(0.0, round(ctx.current_altitude_km + net_lift, 2)))
        actual_net = round(new_alt - ctx.current_altitude_km, 2)
        new_layer = resolve_layer(new_alt, cfg.layers)

        reasons = [
            f"Rarity {ctx.predicted_rarity:.2f} -> +{rarity_lift:.1f} km",
            f"Chain link {ctx.chain_similarity:.2f} -> +{chain_lift:.1f} km",
        ]
        if speed_bonus > 0:
            reasons.append(f"Quick launch -> +{speed_bonus:.1f} km")
        if current_layer.multiplier != 1.0:
            reasons.append(f"{current_layer.name} boost -> x{current_layer.multiplier:.2f}")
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
                "rarity_lift": round(rarity_lift, 2),
                "chain_lift": round(chain_lift, 2),
                "relevance_lift": round(relevance_lift, 2),
                "speed_bonus": speed_bonus,
                "layer_multiplier": current_layer.multiplier,
                "layer_bonus": round(layer_bonus, 2),
                "layer_drag": round(layer_drag, 2),
            },
        )
