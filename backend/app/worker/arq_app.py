from arq import cron
from arq.connections import RedisSettings

from app.config import get_settings
from app.worker.jobs import run_midnight_bonus_job, run_replay_job


class WorkerSettings:
    functions = [run_midnight_bonus_job, run_replay_job]
    cron_jobs = [
        # Run midnight bonus daily at 00:05 UTC for the previous day
        cron(run_midnight_bonus_job, hour=0, minute=5),
    ]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
