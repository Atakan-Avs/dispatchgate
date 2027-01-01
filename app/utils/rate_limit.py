"""Limit collection requests per source, with one shared count in Redis."""

from logging import getLogger
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError

from app.auth import require_collection_key
from app.config import RateLimitSettings
from app.err import RateLimitExceededError
from app.utils.rejections import count_rejection

logger = getLogger(__name__)


def create_redis(settings: RateLimitSettings) -> Redis:
    # Fail fast, so events are not delayed while Redis is down.
    return Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        socket_connect_timeout=0.5,
        socket_timeout=0.5,
        retry=Retry(NoBackoff(), retries=0),
    )


async def count_request(
    redis: Redis, source_id: UUID | None, window_seconds: int
) -> tuple[int, int]:
    key = f"rate_limit:{source_id or 'shared'}"

    async with redis.pipeline() as pipeline:
        pipeline.incr(key)
        # Only the first request starts the window.
        pipeline.expire(key, window_seconds, nx=True)
        pipeline.ttl(key)
        request_count, _, seconds_left = await pipeline.execute()

    return request_count, seconds_left


async def require_collection_rate_limit(
    request: Request,
    source_id: Annotated[UUID | None, Depends(require_collection_key)],
) -> UUID | None:
    settings: RateLimitSettings = request.app.state.rate_limit_settings

    try:
        request_count, seconds_left = await count_request(
            request.app.state.redis, source_id, settings.rate_limit_window_seconds
        )
    except RedisError as error:
        # Losing events is worse than not limiting them for a while.
        logger.warning("Rate limit skipped: %s", type(error).__name__)
        return source_id

    if request_count > settings.rate_limit_requests:
        if source_id is not None:
            count_rejection(request.app.state.rejections, source_id)
        raise RateLimitExceededError(max(seconds_left, 1))

    return source_id
