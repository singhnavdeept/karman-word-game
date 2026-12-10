from datetime import date

from app.game.config_service import build_default_daily_config
from app.schemas import DailyRuleConfig
from app.scoring import ScoringContext, banded_chain_score, get_scoring_engine


def _rule_cfg() -> DailyRuleConfig:
    return DailyRuleConfig.model_validate(
        build_default_daily_config(date(2026, 12, 10), scoring_version="scoring_v2").config_json
    )


def test_banded_chain_score_peaks_in_middle_and_drags_near_duplicate():
    low_q, low_drag = banded_chain_score(0.10)
    sweet_q, sweet_drag = banded_chain_score(0.65)
    echo_q, echo_drag = banded_chain_score(0.96)

    assert sweet_q > low_q
    assert sweet_q > echo_q
    assert low_drag == 0.0
    assert sweet_drag == 0.0
    assert echo_drag > 1.0


def test_scoring_v2_is_prediction_only_and_caps_at_ceiling():
    cfg = _rule_cfg()
    engine = get_scoring_engine("scoring_v2")
    res = engine.score_step(
        ScoringContext(
            raw_answer="alpenglow",
            normalized_answer="alpenglow",
            is_valid=True,
            validation_reason="ok",
            timed_out=False,
            time_taken_ms=4500,
            step_index=5,
            prompt=cfg.prompts[5],
            previous_answer="aurora",
            previous_answers=["aurora"],
            predicted_rarity=0.86,
            chain_similarity=0.65,
            prompt_relevance=0.72,
            current_altitude_km=0.0,
            daily_config=cfg,
        )
    )
    assert res.scoring_version == "scoring_v2"
    assert res.net_lift_km > 10.0
    assert not res.burned_up

    capped_res = engine.score_step(
        ScoringContext(
            raw_answer="parhelion",
            normalized_answer="parhelion",
            is_valid=True,
            validation_reason="ok",
            timed_out=False,
            time_taken_ms=3000,
            step_index=6,
            prompt=cfg.prompts[6],
            previous_answer="alpenglow",
            previous_answers=["alpenglow"],
            predicted_rarity=0.95,
            chain_similarity=0.65,
            prompt_relevance=0.80,
            current_altitude_km=115.0,
            daily_config=cfg,
        )
    )
    assert capped_res.new_altitude_km == cfg.max_altitude_km


def test_thermosphere_does_not_penalize_short_rare_words_like_yuzu():
    cfg = _rule_cfg()
    engine = get_scoring_engine("scoring_v2")
    res = engine.score_step(
        ScoringContext(
            raw_answer="yuzu",
            normalized_answer="yuzu",
            is_valid=True,
            validation_reason="ok",
            timed_out=False,
            time_taken_ms=6000,
            step_index=4,
            prompt=cfg.prompts[4],
            previous_answer="cerulean",
            previous_answers=["cerulean"],
            predicted_rarity=0.84,
            chain_similarity=0.62,
            prompt_relevance=0.60,
            current_altitude_km=86.0,
            daily_config=cfg,
        )
    )
    assert res.drag_km == 0.0
    assert res.net_lift_km > 10.0


def test_mesosphere_burn_up_on_common_word():
    cfg = _rule_cfg()
    engine = get_scoring_engine("scoring_v2")
    res = engine.score_step(
        ScoringContext(
            raw_answer="water",
            normalized_answer="water",
            is_valid=True,
            validation_reason="ok",
            timed_out=False,
            time_taken_ms=12000,
            step_index=3,
            prompt=cfg.prompts[3],
            previous_answer="glacier",
            previous_answers=["compass", "prism", "glacier"],
            predicted_rarity=0.12,
            chain_similarity=0.55,
            prompt_relevance=0.40,
            current_altitude_km=60.0,
            daily_config=cfg,
        )
    )
    assert res.burned_up is True
    assert res.drag_km > 0.0
    assert any("burn-up" in r.lower() for r in res.reasons)
