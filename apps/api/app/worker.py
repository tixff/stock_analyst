"""ARQ worker — analysis jobs + daily tracking cron."""

from arq import cron
from arq.connections import RedisSettings

from app.config import get_settings


async def run_analysis(ctx, run_id: str) -> None:
    from app.routes import execute_run_by_id

    await execute_run_by_id(run_id)


async def evaluate_watchlist(ctx) -> dict:
    from app.db import SessionLocal
    from app.services.tracking import run_tracking_pass

    async with SessionLocal() as session:
        return await run_tracking_pass(session, force_rerun=True)


class WorkerSettings:
    functions = [run_analysis, evaluate_watchlist]
    cron_jobs = [
        # Daily 06:30 UTC (~14:30 CST) — adjust via ops later
        cron(evaluate_watchlist, hour=6, minute=30),
    ]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 2
