import pytest_asyncio

from app.config import Settings
from app.db import Base, create_engine_and_sessionmaker
from app.main import create_app
from app.state.redis_store import InMemoryStateStore


@pytest_asyncio.fixture
async def test_env(tmp_path):
    db_path = tmp_path / "test_karman.db"
    db_url = f"sqlite+aiosqlite:///{db_path.as_posix()}"
    engine, session_factory = create_engine_and_sessionmaker(db_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    store = InMemoryStateStore()
    settings = Settings(
        environment="test",
        database_url=db_url,
        admin_api_key="test-admin-key",
        embedding_backend="hash",
        rarity_backend="prompt_conditioned",
        default_scoring_version="scoring_v2",
    )
    app = create_app(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        state_store=store,
        init_schema=True,
    )
    yield app, session_factory, store
    await engine.dispose()
