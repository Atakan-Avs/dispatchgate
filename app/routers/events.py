from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import AwareDatetime

from app import schemas as schema
from app.auth import require_management_key
from app.database import (
    ConnectionContext,
    get_async_connection,
    get_async_transaction,
)
from app.utils import events as util
from app.utils.rate_limit import require_collection_rate_limit

router = APIRouter(
    prefix="/v1",
)


@router.post("/collect", status_code=204, response_class=Response)
async def collect(
    source_id: Annotated[UUID | None, Depends(require_collection_rate_limit)],
    event: schema.EventCreate,
    conn: Annotated[ConnectionContext, Depends(get_async_transaction)],
) -> None:
    await util.collect(conn=conn, event=event, source_id=source_id)


@router.get("/events")
async def list_events(
    _key: Annotated[None, Depends(require_management_key)],
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    delivery_status: Annotated[
        Literal["all", "pending", "delivered", "failed"], Query()
    ] = "all",
    source_id: Annotated[UUID | None, Query()] = None,
    event_type: Annotated[
        str | None,
        Query(min_length=1, max_length=100, pattern=r"^[a-z][a-z0-9_]*$"),
    ] = None,
    cursor_received_at: Annotated[AwareDatetime | None, Query()] = None,
    cursor_event_id: Annotated[UUID | None, Query()] = None,
) -> list[schema.EventSummary]:
    return await util.list_events(
        conn=conn,
        limit=limit,
        delivery_status=delivery_status,
        source_id=source_id,
        event_type=event_type,
        cursor_received_at=cursor_received_at,
        cursor_event_id=cursor_event_id,
    )


@router.get("/events/{event_id}")
async def get_event(
    _key: Annotated[None, Depends(require_management_key)],
    event_id: UUID,
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
) -> schema.EventDetail:
    return await util.get_event(conn=conn, event_id=event_id)


@router.get("/events/{event_id}/attempts")
async def list_delivery_attempts(
    _key: Annotated[None, Depends(require_management_key)],
    event_id: UUID,
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
) -> list[schema.EventDeliveryAttempt]:
    return await util.list_delivery_attempts(
        conn=conn,
        event_id=event_id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/events/{event_id}/replay",
    status_code=204,
    response_class=Response,
)
async def replay_event(
    _key: Annotated[None, Depends(require_management_key)],
    event_id: UUID,
    conn: Annotated[ConnectionContext, Depends(get_async_transaction)],
) -> None:
    await util.replay_event(conn=conn, event_id=event_id)
