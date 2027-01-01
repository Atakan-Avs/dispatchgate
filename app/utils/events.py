from datetime import datetime
from json import dumps
from typing import Literal
from uuid import UUID

from app import schemas as schema
from app.async_queries import (
    get_event_by_id,
    get_webhook_delivery_for_replay,
    has_identical_event,
    insert_event,
    list_event_delivery_attempts,
    list_recent_events,
    replay_webhook_delivery,
)
from app.database import ConnectionContext
from app.err import (
    EventIdConflictError,
    EventNotFoundError,
    IncompleteEventCursorError,
    WebhookDeliveryNotFailedError,
    WebhookDeliveryNotFoundError,
)


async def collect(
    conn: ConnectionContext,
    event: schema.EventCreate,
    source_id: UUID | None = None,
) -> None:
    payload = dumps(event.payload, allow_nan=False)

    async with conn as connection:
        inserted = await insert_event(
            connection,
            event_id=event.event_id,
            event_type=event.event_type,
            occurred_at=event.occurred_at,
            payload=payload,
            source_id=source_id,
        )

        if next(inserted.all(), None) is not None:
            return

        existing = await has_identical_event(
            connection,
            event_id=event.event_id,
            event_type=event.event_type,
            occurred_at=event.occurred_at,
            payload=payload,
            source_id=source_id,
        )
        row = next(existing.all(), None)

        if row is None or not row.has_identical_event:
            raise EventIdConflictError()


async def list_events(
    conn: ConnectionContext,
    limit: int,
    delivery_status: Literal["all", "pending", "delivered", "failed"],
    source_id: UUID | None = None,
    event_type: str | None = None,
    cursor_received_at: datetime | None = None,
    cursor_event_id: UUID | None = None,
) -> list[schema.EventSummary]:
    if (cursor_received_at is None) != (cursor_event_id is None):
        raise IncompleteEventCursorError()

    async with conn as connection:
        result = await list_recent_events(
            connection,
            limit=limit,
            delivery_status=delivery_status,
            source_id=source_id,
            event_type=event_type,
            cursor_received_at=cursor_received_at,
            cursor_event_id=cursor_event_id,
        )
        return [
            schema.EventSummary.model_validate(row, from_attributes=True)
            for row in result.all()
        ]


async def get_event(
    conn: ConnectionContext,
    event_id: UUID,
) -> schema.EventDetail:
    async with conn as connection:
        result = await get_event_by_id(
            connection,
            event_id=event_id,
        )

        row = next(result.all(), None)

        if row is None:
            raise EventNotFoundError()

        return schema.EventDetail.model_validate(row, from_attributes=True)


async def list_delivery_attempts(
    conn: ConnectionContext,
    event_id: UUID,
    limit: int,
    offset: int,
) -> list[schema.EventDeliveryAttempt]:
    async with conn as connection:
        event = await get_event_by_id(
            connection,
            event_id=event_id,
        )

        if next(event.all(), None) is None:
            raise EventNotFoundError()

        result = await list_event_delivery_attempts(
            connection,
            event_id=event_id,
            limit=limit,
            offset=offset,
        )

        return [
            schema.EventDeliveryAttempt.model_validate(row, from_attributes=True)
            for row in result.all()
        ]


async def replay_event(conn: ConnectionContext, event_id: UUID) -> None:
    async with conn as connection:
        result = await get_webhook_delivery_for_replay(
            connection,
            event_id=event_id,
        )
        delivery = next(result.all(), None)

        if delivery is None:
            raise WebhookDeliveryNotFoundError()

        if delivery.status != "failed":
            raise WebhookDeliveryNotFailedError()

        result = await replay_webhook_delivery(
            connection,
            event_id=event_id,
        )

        if next(result.all(), None) is None:
            raise WebhookDeliveryNotFailedError()
