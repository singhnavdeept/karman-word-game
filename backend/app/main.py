import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.admin.router import router as admin_router
from app.config import Settings, get_settings
from app.db import Base, get_db, get_engine, get_session_factory
from app.events.bus import EventBus
from app.game.router import router as game_router
from app.game.service import GameService, register_event_subscribers
from app.metrics.router import router as metrics_router
from app.ml.embeddings import PromptCalibrationIndex, build_embedding_provider
from app.ml.rarity import build_rarity_predictor
from app.ml.validation import build_answer_validator
from app.state.redis_store import InMemoryStateStore, LiveStateStore, RedisStateStore

logger = logging.getLogger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    engine: AsyncEngine | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    state_store: LiveStateStore | None = None,
    init_schema: bool = False,
) -> FastAPI:
    cfg = settings or get_settings()
    db_engine = engine or get_engine()
    db_factory = session_factory or get_session_factory()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if init_schema or cfg.environment in ("development", "test"):
            async with db_engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

        store: LiveStateStore
        if state_store is not None:
            store = state_store
        elif cfg.environment == "test":
            store = InMemoryStateStore()
        else:
            redis_store = RedisStateStore(cfg.redis_url)
            try:
                await redis_store.client.ping()
                store = redis_store
            except (RedisError, OSError):
                logger.warning("Redis unavailable at %s; falling back to InMemoryStateStore", cfg.redis_url)
                await redis_store.close()
                store = InMemoryStateStore()

        event_bus = EventBus()
        register_event_subscribers(event_bus, db_factory, store)

        embedder = build_embedding_provider(
            cfg.embedding_backend, cfg.embedding_model_name, cfg.embedding_dim
        )
        # Warm MiniLM in a worker thread on startup so the first player answer never waits on model load
        if cfg.embedding_backend == "sentence_transformer" and hasattr(embedder, "_load"):
            await asyncio.to_thread(embedder._load)
        calibration = PromptCalibrationIndex(embedder)
        rarity = build_rarity_predictor(cfg.rarity_backend)
        validator = build_answer_validator(
            state_store=store,
            embedder=embedder,
            calibration=calibration,
            llm_endpoint=cfg.validation_llm_endpoint,
            llm_api_key=cfg.validation_llm_api_key,
            llm_model=cfg.validation_llm_model,
        )

        app.state.settings = cfg
        app.state.state_store = store
        app.state.event_bus = event_bus
        app.state.game_service = GameService(
            state_store=store,
            event_bus=event_bus,
            embedder=embedder,
            rarity_predictor=rarity,
            validator=validator,
            calibration=calibration,
        )
        try:
            yield
        finally:
            await store.close()

    app = FastAPI(title="Kármán API", version="0.1.0", lifespan=lifespan)

    origins = [o.strip() for o in cfg.cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if session_factory is not None:
        async def _override_get_db():
            async with session_factory() as session:
                yield session

        app.dependency_overrides[get_db] = _override_get_db

    app.include_router(game_router)
    app.include_router(admin_router)
    app.include_router(metrics_router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "karman"}

    return app


app = create_app()
