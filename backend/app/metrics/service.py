import math
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Climb, ClimbResult, Player, RarityObservation
from app.schemas import DailyMetricPoint, MetricsOverviewResponse


async def compute_metrics_overview(session: AsyncSession) -> MetricsOverviewResponse:
    today = datetime.now(UTC).date()

    players = list((await session.execute(select(Player))).scalars().all())
    climbs = list((await session.execute(select(Climb))).scalars().all())
    results = list((await session.execute(select(ClimbResult))).scalars().all())
    rarity_obs = list((await session.execute(select(RarityObservation))).scalars().all())

    results_by_climb = {}
    for res in results:
        results_by_climb[res.climb_id] = res

    climbs_by_day: dict[date, list[Climb]] = defaultdict(list)
    player_days: dict[str, set[date]] = defaultdict(set)
    for c in climbs:
        climbs_by_day[c.day_date].append(c)
        player_days[c.player_id].add(c.day_date)

    obs_by_day: dict[date, list[RarityObservation]] = defaultdict(list)
    for o in rarity_obs:
        obs_by_day[o.day_date].append(o)

    daily_series: list[DailyMetricPoint] = []
    for d in sorted(climbs_by_day.keys()):
        day_climbs = climbs_by_day[d]
        unique_players = len({c.player_id for c in day_climbs})
        completed = [c for c in day_climbs if c.status == "completed"]
        comp_rate = round(len(completed) / unique_players, 4) if unique_players else 0.0
        altitudes = [
            results_by_climb[c.id].total_altitude_km
            for c in completed
            if c.id in results_by_climb
        ]
        avg_alt = round(sum(altitudes) / len(altitudes), 2) if altitudes else 0.0
        day_obs = obs_by_day.get(d, [])
        day_mae = (
            round(sum(o.abs_error for o in day_obs) / len(day_obs), 4) if day_obs else None
        )
        daily_series.append(
            DailyMetricPoint(
                day_date=d,
                daily_players=unique_players,
                completed_climbs=len(completed),
                completion_rate=comp_rate,
                avg_altitude_km=avg_alt,
                rarity_mae=day_mae,
            )
        )

    # Cohort retention: Day-3 and Day-7 return rates
    d3_eligible = 0
    d3_returned = 0
    d7_eligible = 0
    d7_returned = 0

    for days in player_days.values():
        first_day = min(days)
        if (today - first_day) >= timedelta(days=3):
            d3_eligible += 1
            if any((d - first_day).days >= 3 for d in days):
                d3_returned += 1
        if (today - first_day) >= timedelta(days=7):
            d7_eligible += 1
            if any((d - first_day).days >= 7 for d in days):
                d7_returned += 1

    d3_rate = round(d3_returned / d3_eligible, 4) if d3_eligible else 0.0
    d7_rate = round(d7_returned / d7_eligible, 4) if d7_eligible else 0.0

    # Overall rarity prediction error
    if rarity_obs:
        mae = round(sum(o.abs_error for o in rarity_obs) / len(rarity_obs), 4)
        mse = sum((o.actual_rarity - o.predicted_rarity) ** 2 for o in rarity_obs) / len(rarity_obs)
        rmse = round(math.sqrt(mse), 4)
    else:
        mae = None
        rmse = None

    top_errors = sorted(rarity_obs, key=lambda o: o.abs_error, reverse=True)[:10]
    top_error_words = [
        {
            "day_date": o.day_date.isoformat(),
            "prompt_id": o.prompt_id,
            "answer": o.normalized_answer,
            "predicted_rarity": o.predicted_rarity,
            "actual_rarity": o.actual_rarity,
            "actual_count": o.actual_count,
            "total_submissions": o.total_submissions,
            "abs_error": o.abs_error,
        }
        for o in top_errors
    ]

    today_climbs = climbs_by_day.get(today, [])
    today_players = len({c.player_id for c in today_climbs})
    today_completed = sum(1 for c in today_climbs if c.status == "completed")
    today_comp_rate = round(today_completed / today_players, 4) if today_players else 0.0

    return MetricsOverviewResponse(
        total_players=len(players),
        total_climbs=len(climbs),
        today_players=today_players,
        today_completion_rate=today_comp_rate,
        day_3_return_rate=d3_rate,
        day_7_return_rate=d7_rate,
        overall_rarity_mae=mae,
        overall_rarity_rmse=rmse,
        daily_series=daily_series,
        top_error_words=top_error_words,
    )
