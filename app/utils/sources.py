from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID, uuid4

from app.async_queries import (
    create_event_source,
    get_event_source,
    get_event_source_stats,
    get_event_source_timeline,
    get_event_source_traffic,
    list_event_source_alerts,
    list_event_source_analyses,
    list_event_sources,
    update_event_source_api_key,
    update_event_source_status,
)
from app.database import ConnectionContext
from app.err import (
    EventSourceAlreadyExistsError,
    EventSourceNotFoundError,
    IncompleteAlertCursorError,
    InvalidTrafficTimeRangeError,
)
from app.schemas import (
    EventSourceAlert,
    EventSourceAnalysis,
    EventSourceApiKey,
    EventSourceStats,
    EventSourceSummary,
    EventSourceTimeline,
    EventSourceTraffic,
)
from app.utils.alerts import resolve_alert


async def create_source(conn: ConnectionContext, name: str) -> EventSourceSummary:
    async with conn as connection:
        result = await create_event_source(
            connection,
            source_id=uuid4(),
            name=name,
        )
        row = next(result.all(), None)

        if row is None:
            raise EventSourceAlreadyExistsError()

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
            raise EventSourceNotFoundError()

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
            raise EventSourceNotFoundError()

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
        raise InvalidTrafficTimeRangeError() from error

    if (
        start_at >= end_at
        or end_at - start_at > timedelta(hours=24)
        or start_at.second
        or start_at.microsecond
        or end_at.second
        or end_at.microsecond
    ):
        raise InvalidTrafficTimeRangeError()

    async with conn as connection:
        result = await get_event_source_traffic(
            connection,
            source_id=source_id,
            start_at=start_at,
            end_at=end_at,
        )

        rows = list(result.all())

        if not rows:
            raise EventSourceNotFoundError()

        return [
            EventSourceTraffic.model_validate(row, from_attributes=True) for row in rows
        ]


async def get_source_timeline(
    conn: ConnectionContext,
    source_id: UUID,
    start_at: datetime,
    end_at: datetime,
) -> list[EventSourceTimeline]:
    try:
        start_at = start_at.astimezone(UTC)
        end_at = end_at.astimezone(UTC)
    except OverflowError as error:
        raise InvalidTrafficTimeRangeError() from error

    if (
        start_at >= end_at
        or end_at - start_at > timedelta(hours=24)
        or start_at.second
        or start_at.microsecond
        or end_at.second
        or end_at.microsecond
    ):
        raise InvalidTrafficTimeRangeError()

    async with conn as connection:
        result = await get_event_source_timeline(
            connection,
            source_id=source_id,
            start_at=start_at,
            end_at=end_at,
        )

        rows = list(result.all())

        if not rows:
            raise EventSourceNotFoundError()

        return [
            EventSourceTimeline.model_validate(row, from_attributes=True)
            for row in rows
        ]


async def list_source_analyses(
    conn: ConnectionContext,
    source_id: UUID,
    limit: int,
    cursor_minute: datetime | None,
    is_anomaly: bool | None,
) -> list[EventSourceAnalysis]:
    async with conn as connection:
        source = await get_event_source(
            connection,
            source_id=source_id,
        )

        if next(source.all(), None) is None:
            raise EventSourceNotFoundError()

        result = await list_event_source_analyses(
            connection,
            source_id=source_id,
            limit=limit,
            cursor_minute=cursor_minute,
            is_anomaly=is_anomaly,
        )

        return [
            EventSourceAnalysis.model_validate(row, from_attributes=True)
            for row in result.all()
        ]


async def list_source_alerts(
    conn: ConnectionContext,
    source_id: UUID,
    limit: int,
    status: Literal["all", "open", "resolved"],
    cursor_started_at: datetime | None,
    cursor_alert_id: UUID | None,
) -> list[EventSourceAlert]:
    if (cursor_started_at is None) != (cursor_alert_id is None):
        raise IncompleteAlertCursorError()

    async with conn as connection:
        source = await get_event_source(
            connection,
            source_id=source_id,
        )

        if next(source.all(), None) is None:
            raise EventSourceNotFoundError()

        result = await list_event_source_alerts(
            connection,
            source_id=source_id,
            status=status,
            cursor_started_at=cursor_started_at,
            cursor_alert_id=cursor_alert_id,
            limit=limit,
        )

        return [
            EventSourceAlert.model_validate(row, from_attributes=True)
            for row in result.all()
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
            raise EventSourceNotFoundError()

        if not is_active:
            # Inactive sources are not analyzed, so nothing else would resolve it.
            await resolve_alert(connection, source_id, datetime.now(UTC))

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
            raise EventSourceNotFoundError()

        return EventSourceApiKey(
            source_id=source_id,
            api_key=api_key,
        )
