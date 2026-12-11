from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.game.service import GameService
from app.schemas import (
    AccountLinkRequest,
    AccountRecoverRequest,
    AccountResponse,
    ClimbStateResponse,
    StartClimbRequest,
    SubmitAnswerRequest,
)

router = APIRouter(prefix="/api/game", tags=["game"])


def get_game_service(request: Request) -> GameService:
    return request.app.state.game_service


@router.post("/climb/start", response_model=ClimbStateResponse)
async def start_or_resume_climb(
    payload: StartClimbRequest,
    session: AsyncSession = Depends(get_db),
    service: GameService = Depends(get_game_service),
) -> ClimbStateResponse:
    return await service.start_or_resume_climb(session, payload.device_id, payload.day_date)


@router.get("/climb/today", response_model=ClimbStateResponse)
async def get_today_climb(
    device_id: str,
    day_date: date | None = None,
    session: AsyncSession = Depends(get_db),
    service: GameService = Depends(get_game_service),
) -> ClimbStateResponse:
    return await service.preview_or_resume_climb(session, device_id, day_date)


@router.post("/climb/answer", response_model=ClimbStateResponse)
async def submit_answer(
    payload: SubmitAnswerRequest,
    session: AsyncSession = Depends(get_db),
    service: GameService = Depends(get_game_service),
) -> ClimbStateResponse:
    try:
        return await service.submit_answer(
            session, payload.device_id, payload.answer, payload.day_date
        )
    except PermissionError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc


@router.post("/account/link", response_model=AccountResponse)
async def link_account(
    payload: AccountLinkRequest,
    session: AsyncSession = Depends(get_db),
    service: GameService = Depends(get_game_service),
) -> AccountResponse:
    try:
        return await service.link_account(session, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/account/recover", response_model=AccountResponse)
async def recover_account(
    payload: AccountRecoverRequest,
    session: AsyncSession = Depends(get_db),
    service: GameService = Depends(get_game_service),
) -> AccountResponse:
    try:
        return await service.recover_account(session, payload)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.get("/server-time")
async def server_time() -> dict:
    return {"utc": datetime.now(UTC).isoformat()}
