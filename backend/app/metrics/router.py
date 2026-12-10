from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.metrics.service import compute_metrics_overview
from app.schemas import MetricsOverviewResponse

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("/overview", response_model=MetricsOverviewResponse)
async def metrics_overview(session: AsyncSession = Depends(get_db)) -> MetricsOverviewResponse:
    return await compute_metrics_overview(session)
