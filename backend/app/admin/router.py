from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_db
from app.game.config_service import get_or_create_daily_config, list_daily_configs
from app.game.service import GameService
from app.models import DailyConfig
from app.schemas import (
    DailyConfigResponse,
    DailyConfigUpsert,
    DailyRuleConfig,
    MidnightBonusRunResponse,
    ReplayRequest,
    ReplayResponse,
)
from app.scoring.registry import get_scoring_engine, list_scoring_versions

router = APIRouter(prefix="/api/admin", tags=["admin"])


def require_admin(request: Request, x_admin_key: str = Header(default="")) -> None:
    expected = getattr(request.app.state, "settings", get_settings()).admin_api_key
    if x_admin_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Admin-Key")


def get_game_service(request: Request) -> GameService:
    return request.app.state.game_service


@router.get("/scoring-versions", dependencies=[Depends(require_admin)])
async def scoring_versions() -> dict[str, list[str]]:
    return {"versions": list_scoring_versions()}


@router.get("/configs", response_model=list[DailyConfigResponse], dependencies=[Depends(require_admin)])
async def get_configs(session: AsyncSession = Depends(get_db)) -> list[DailyConfigResponse]:
    rows = await list_daily_configs(session)
    return [
        DailyConfigResponse(
            day_date=r.day_date,
            title=r.title,
            scoring_version=r.scoring_version,
            config=DailyRuleConfig.model_validate(r.config_json),
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.get(
    "/configs/{day_date}",
    response_model=DailyConfigResponse,
    dependencies=[Depends(require_admin)],
)
async def get_config_for_day(
    day_date: date,
    session: AsyncSession = Depends(get_db),
) -> DailyConfigResponse:
    row = await get_or_create_daily_config(session, day_date)
    return DailyConfigResponse(
        day_date=row.day_date,
        title=row.title,
        scoring_version=row.scoring_version,
        config=DailyRuleConfig.model_validate(row.config_json),
        updated_at=row.updated_at,
    )


@router.put(
    "/configs/{day_date}",
    response_model=DailyConfigResponse,
    dependencies=[Depends(require_admin)],
)
async def upsert_config_for_day(
    day_date: date,
    payload: DailyConfigUpsert,
    session: AsyncSession = Depends(get_db),
) -> DailyConfigResponse:
    # Validate scoring_version exists before persisting config
    try:
        get_scoring_engine(payload.scoring_version)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if len(payload.config.prompts) != 7:
        raise HTTPException(status_code=400, detail="Daily config must contain exactly 7 prompts.")

    row = await session.get(DailyConfig, day_date)
    now = datetime.now(UTC)
    if row is None:
        row = DailyConfig(
            day_date=day_date,
            title=payload.title,
            scoring_version=payload.scoring_version,
            config_json=payload.config.model_dump(mode="json"),
            created_at=now,
            updated_at=now,
        )
        session.add(row)
    else:
        row.title = payload.title
        row.scoring_version = payload.scoring_version
        row.config_json = payload.config.model_dump(mode="json")
        row.updated_at = now

    await session.commit()
    await session.refresh(row)
    return DailyConfigResponse(
        day_date=row.day_date,
        title=row.title,
        scoring_version=row.scoring_version,
        config=DailyRuleConfig.model_validate(row.config_json),
        updated_at=row.updated_at,
    )


@router.post("/replay", response_model=ReplayResponse, dependencies=[Depends(require_admin)])
async def trigger_replay(
    payload: ReplayRequest,
    session: AsyncSession = Depends(get_db),
    service: GameService = Depends(get_game_service),
) -> ReplayResponse:
    try:
        get_scoring_engine(payload.scoring_version)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await service.replay_day(session, payload.day_date, payload.scoring_version)


@router.post(
    "/midnight-bonus/{day_date}",
    response_model=MidnightBonusRunResponse,
    dependencies=[Depends(require_admin)],
)
async def trigger_midnight_bonus(
    day_date: date,
    session: AsyncSession = Depends(get_db),
    service: GameService = Depends(get_game_service),
) -> MidnightBonusRunResponse:
    return await service.compute_midnight_bonus(session, day_date)
