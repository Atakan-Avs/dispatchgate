from math import ceil
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request

from app.auth import require_collection_key
from app.config import RateLimitSettings
from app.err import RateLimitExceededError
from app.utils.rejections import count_rejection


def check_rate_limit(
    windows: dict[UUID | None, tuple[float, int]],
    source_id: UUID | None,
    limit: int,
    window_seconds: int,
) -> int | None:
    now = monotonic()

    window_start, request_count = windows.get(source_id, (now, 0))

    if now - window_start >= window_seconds:
        window_start = now
        request_count = 0

    if request_count >= limit:
        return ceil(window_seconds - (now - window_start))

    windows[source_id] = (window_start, request_count + 1)

    return None


def clear_expired_windows(
    windows: dict[UUID | None, tuple[float, int]],
    window_seconds: int,
) -> None:
    now = monotonic()

    expired_sources = [
        source_id
        for source_id, (window_start, _) in windows.items()
        if now - window_start >= window_seconds
    ]

    for source_id in expired_sources:
        del windows[source_id]


async def require_collection_rate_limit(
    request: Request,
    source_id: Annotated[UUID | None, Depends(require_collection_key)],
) -> UUID | None:
    settings: RateLimitSettings = request.app.state.rate_limit_settings
    windows: dict[UUID | None, tuple[float, int]] = request.app.state.rate_limit_windows

    now = monotonic()
    last_cleanup: float = request.app.state.rate_limit_last_cleanup

    if now - last_cleanup >= settings.rate_limit_window_seconds:
        clear_expired_windows(windows, settings.rate_limit_window_seconds)
        request.app.state.rate_limit_last_cleanup = now

    retry_after = check_rate_limit(
        windows=windows,
        source_id=source_id,
        limit=settings.rate_limit_requests,
        window_seconds=settings.rate_limit_window_seconds,
    )

    if retry_after is not None:
        if source_id is not None:
            count_rejection(request.app.state.rejections, source_id)
        raise RateLimitExceededError(retry_after)

    return source_id
