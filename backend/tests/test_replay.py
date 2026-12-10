from datetime import date

import pytest
from sqlalchemy import select

from app.events.bus import EventBus
from app.game.service import GameService, register_event_subscribers
from app.ml.embeddings import PromptCalibrationIndex, SemanticHashEmbeddingProvider
from app.ml.rarity import PromptConditionedRarityPredictor
from app.ml.validation import HybridAnswerValidator
from app.models import ClimbResult, ComputedStepScore, RawAnswer


@pytest.mark.asyncio
async def test_replay_and_midnight_bonus_preserve_raw_facts_and_provenance(test_env):
    _app, session_factory, store = test_env
    bus = EventBus()
    register_event_subscribers(bus, session_factory, store)

    embedder = SemanticHashEmbeddingProvider()
    calibration = PromptCalibrationIndex(embedder)
    service = GameService(
        state_store=store,
        event_bus=bus,
        embedder=embedder,
        rarity_predictor=PromptConditionedRarityPredictor(),
        validator=HybridAnswerValidator(store, embedder, calibration),
        calibration=calibration,
    )

    play_day = date(2026, 12, 9)
    answers = ["astrolabe", "alpenglow", "squall", "permafrost", "caravel", "parhelion", "monolith"]

    async with session_factory() as session:
        await service.start_or_resume_climb(session, "device-alpha", play_day)
        for ans in answers:
            state = await service.submit_answer(session, "device-alpha", ans, play_day)
        assert state.status == "completed"
        assert len(state.steps) == 7
        assert state.result is not None
        assert state.result.scoring_version == "scoring_v2"
        assert state.result.embedding_model == embedder.model_name
        assert state.result.rarity_model == "prompt-conditioned-v2"
        assert len(state.result.config_hash) == 16

        # Second player submits common answers
        await service.start_or_resume_climb(session, "device-beta", play_day)
        for ans in ["compass", "mirror", "wind", "fossil", "ship", "cloud", "pyramid"]:
            await service.submit_answer(session, "device-beta", ans, play_day)

        # Replay under scoring_v1
        replay = await service.replay_day(session, play_day, "scoring_v1")
        assert replay.climbs_rescored == 2
        assert replay.steps_rescored == 14

        raws = (
            await session.execute(select(RawAnswer).where(RawAnswer.day_date == play_day))
        ).scalars().all()
        assert len(raws) == 14

        v2_scores = (
            await session.execute(
                select(ComputedStepScore).where(ComputedStepScore.scoring_version == "scoring_v2")
            )
        ).scalars().all()
        v1_scores = (
            await session.execute(
                select(ComputedStepScore).where(ComputedStepScore.scoring_version == "scoring_v1")
            )
        ).scalars().all()
        assert len(v2_scores) == 14
        assert len(v1_scores) == 14
        assert all(s.config_hash != "" for s in v2_scores)

        # Midnight bonus is extra lift only, never negative
        bonus_res = await service.compute_midnight_bonus(session, play_day)
        assert bonus_res.total_bonus_km >= 0.0

        results = (
            await session.execute(select(ClimbResult).where(ClimbResult.day_date == play_day))
        ).scalars().all()
        assert all(r.midnight_bonus_km >= 0.0 for r in results)
        assert all(r.total_altitude_km >= r.base_altitude_km for r in results)
