"""Enqueue helpers for ARQ with inline fallback."""

from __future__ import annotations

import logging

from app.config import get_settings

logger = logging.getLogger(__name__)


async def enqueue_analysis(run_id: str) -> bool:
    """Return True if enqueued to Redis/ARQ; False if caller should run inline."""
    settings = get_settings()
    try:
        from arq import create_pool
        from arq.connections import RedisSettings

        redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await redis.enqueue_job("run_analysis", run_id)
            logger.info("enqueued analysis %s", run_id)
            return True
        finally:
            await redis.aclose()
    except Exception as exc:  # noqa: BLE001
        logger.warning("ARQ enqueue failed (%s); inline_fallback=%s", exc, settings.inline_analysis_fallback)
        return False
