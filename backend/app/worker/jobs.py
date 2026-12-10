import logging
from datetime import UTC, date, datetime, timedelta

from app.config import get_settings
from app.db import get_session_factory
from app.events.bus import EventBus
from app.game.service import GameService, register_event_subscribers
from app.ml.embeddings import PromptCalibrationIndex, build_embedding_provider
from app.ml.rarity import build_rarity_predictor
from app.ml.validation import build_answer_validator
from app.state.redis_store import RedisStateStore

logger = logging.getLogger(__name__)


def _build_worker_service() -> tuple[GameService, RedisStateStore]:
    settings = get_settings()
    state_store = RedisStateStore(settings.redis_url)
    event_bus = EventBus()
    register_event_subscribers(event_bus, get_session_factory(), state_store)
    embedder = build_embedding_provider(
        settings.embedding_backend, settings.embedding_model_name, settings.embedding_dim
    )
    calibration = PromptCalibrationIndex(embedder)
    rarity = build_rarity_predictor(settings.rarity_backend)
    validator = build_answer_validator(
        state_store=state_store,
        embedder=embedder,
        calibration=calibration,
        llm_endpoint=settings.validation_llm_endpoint,
        llm_api_key=settings.validation_llm_api_key,
        llm_model=settings.validation_llm_model,
    )
    service = GameService(
        state_store=state_store,
        event_bus=event_bus,
        embedder=embedder,
        rarity_predictor=rarity,
        validator=validator,
        calibration=calibration,
    )
    return service, state_store


async def run_midnight_bonus_job(ctx: dict, day_iso: str | None = None) -> dict:
    target_day = (
        date.fromisoformat(day_iso)
        if day_iso
        else (datetime.now(UTC).date() - timedelta(days=1))
    )
    service, store = _build_worker_service()
    try:
        async with get_session_factory()() as session:
            res = await service.compute_midnight_bonus(session, target_day)
            logger.info("Midnight bonus complete for %s: %s", target_day, res.model_dump())
            return res.model_dump(mode="json")
    finally:
        await store.close()


async def run_replay_job(ctx: dict, day_iso: str, scoring_version: str) -> dict:
    target_day = date.fromisoformat(day_iso)
    service, store = _build_worker_service()
    try:
        async with get_session_factory()() as session:
            res = await service.replay_day(session, target_day, scoring_version)
            logger.info("Replay complete for %s (%s): %s", target_day, scoring_version, res.model_dump())
            return res.model_dump(mode="json")
    finally:
        await store.close()
