from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID, uuid4

from fastapi import HTTPException, status

from app.async_queries import (
    create_event_source,
    get_event_source,
    get_event_source_stats,
    get_event_source_traffic,
    list_event_sources,
    update_event_source_api_key,
    update_event_source_status,
)
from app.database import ConnectionContext
from app.err import (
    EVENT_SOURCE_ALREADY_EXISTS,
    EVENT_SOURCE_NOT_FOUND,
    INVALID_TRAFFIC_TIME_RANGE,
)
from app.schemas import (
    EventSourceApiKey,
    EventSourceStats,
    EventSourceSummary,
    EventSourceTraffic,
)


async def create_source(conn: ConnectionContext, name: str) -> EventSourceSummary:
    async with conn as connection:
        result = await create_event_source(
            connection,
            source_id=uuid4(),
            name=name,
        )
        row = next(result.all(), None)

        if row is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=EVENT_SOURCE_ALREADY_EXISTS,
            )

        return EventSourceSummary.model_validate(row, from_attributes=True)


async def list_sources(
    conn: ConnectionContext, limit: int, offset: int
) -> list[EventSourceSummary]:
    async with conn as connection:
        result = await list_event_sources(
            connection,
            limit=limit,
            offset=offset,
        )
        return [
            EventSourceSummary.model_validate(row, from_attributes=True)
            for row in result.all()
        ]


async def get_source(conn: ConnectionContext, source_id: UUID) -> EventSourceSummary:
    async with conn as connection:
        result = await get_event_source(
            connection,
            source_id=source_id,
        )
        row = next(result.all(), None)

        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=EVENT_SOURCE_NOT_FOUND,
            )

        return EventSourceSummary.model_validate(row, from_attributes=True)


async def get_source_stats(
    conn: ConnectionContext, source_id: UUID
) -> EventSourceStats:
    async with conn as connection:
        result = await get_event_source_stats(
            connection,
            source_id=source_id,
        )

        row = next(result.all(), None)

        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=EVENT_SOURCE_NOT_FOUND,
            )

        return EventSourceStats.model_validate(row, from_attributes=True)


async def get_source_traffic(
    conn: ConnectionContext,
    source_id: UUID,
    start_at: datetime,
    end_at: datetime,
) -> list[EventSourceTraffic]:
    try:
        start_at = start_at.astimezone(UTC)
        end_at = end_at.astimezone(UTC)
    except OverflowError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=INVALID_TRAFFIC_TIME_RANGE,
        ) from error

    if (
        start_at >= end_at
        or end_at - start_at > timedelta(hours=24)
        or start_at.second
        or start_at.microsecond
        or end_at.second
        or end_at.microsecond
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=INVALID_TRAFFIC_TIME_RANGE,
        )

    async with conn as connection:
        result = await get_event_source_traffic(
            connection,
            source_id=source_id,
            start_at=start_at,
            end_at=end_at,
        )

        rows = list(result.all())

        if not rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=EVENT_SOURCE_NOT_FOUND,
            )

        return [
            EventSourceTraffic.model_validate(row, from_attributes=True) for row in rows
        ]


async def update_source(
    conn: ConnectionContext, source_id: UUID, is_active: bool
) -> EventSourceSummary:
    async with conn as connection:
        result = await update_event_source_status(
            connection,
            source_id=source_id,
            is_active=is_active,
        )
        row = next(result.all(), None)

        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=EVENT_SOURCE_NOT_FOUND,
            )

        return EventSourceSummary.model_validate(row, from_attributes=True)


async def rotate_source_api_key(
    conn: ConnectionContext, source_id: UUID
) -> EventSourceApiKey:
    api_key = token_urlsafe(32)
    api_key_hash = sha256(api_key.encode("ascii")).hexdigest()

    async with conn as connection:
        result = await update_event_source_api_key(
            connection,
            source_id=source_id,
            api_key_hash=api_key_hash,
        )
        row = next(result.all(), None)

        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=EVENT_SOURCE_NOT_FOUND,
            )

        return EventSourceApiKey(
            source_id=source_id,
            api_key=api_key,
        )
