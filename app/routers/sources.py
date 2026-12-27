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
from app.utils import sources as util

router = APIRouter(prefix="/v1/sources", tags=["sources"])


@router.post("", status_code=201)
async def create_source(
    _key: Annotated[None, Depends(require_management_key)],
    source: schema.EventSourceCreate,
    conn: Annotated[ConnectionContext, Depends(get_async_transaction)],
) -> schema.EventSourceSummary:
    return await util.create_source(conn=conn, name=source.name)


@router.get("")
async def list_sources(
    _key: Annotated[None, Depends(require_management_key)],
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
) -> list[schema.EventSourceSummary]:
    return await util.list_sources(conn=conn, limit=limit, offset=offset)


@router.get("/{source_id}")
async def get_source(
    _key: Annotated[None, Depends(require_management_key)],
    source_id: UUID,
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
) -> schema.EventSourceSummary:
    return await util.get_source(conn=conn, source_id=source_id)


@router.get("/{source_id}/stats")
async def get_source_stats(
    _key: Annotated[None, Depends(require_management_key)],
    source_id: UUID,
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
) -> schema.EventSourceStats:
    return await util.get_source_stats(conn=conn, source_id=source_id)


@router.get("/{source_id}/traffic")
async def get_source_traffic(
    _key: Annotated[None, Depends(require_management_key)],
    source_id: UUID,
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
    start_at: AwareDatetime,
    end_at: AwareDatetime,
) -> list[schema.EventSourceTraffic]:
    return await util.get_source_traffic(
        conn=conn,
        source_id=source_id,
        start_at=start_at,
        end_at=end_at,
    )


@router.get("/{source_id}/timeline")
async def get_source_timeline(
    _key: Annotated[None, Depends(require_management_key)],
    source_id: UUID,
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
    start_at: AwareDatetime,
    end_at: AwareDatetime,
) -> list[schema.EventSourceTimeline]:
    return await util.get_source_timeline(
        conn=conn,
        source_id=source_id,
        start_at=start_at,
        end_at=end_at,
    )


@router.get("/{source_id}/analyses")
async def list_source_analyses(
    _key: Annotated[None, Depends(require_management_key)],
    source_id: UUID,
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor_minute: Annotated[AwareDatetime | None, Query()] = None,
    is_anomaly: Annotated[bool | None, Query()] = None,
) -> list[schema.EventSourceAnalysis]:
    return await util.list_source_analyses(
        conn=conn,
        source_id=source_id,
        limit=limit,
        cursor_minute=cursor_minute,
        is_anomaly=is_anomaly,
    )


@router.get("/{source_id}/alerts")
async def list_source_alerts(
    _key: Annotated[None, Depends(require_management_key)],
    source_id: UUID,
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    status: Annotated[Literal["all", "open", "resolved"], Query()] = "all",
    cursor_started_at: Annotated[AwareDatetime | None, Query()] = None,
    cursor_alert_id: Annotated[UUID | None, Query()] = None,
) -> list[schema.EventSourceAlert]:
    return await util.list_source_alerts(
        conn=conn,
        source_id=source_id,
        limit=limit,
        status=status,
        cursor_started_at=cursor_started_at,
        cursor_alert_id=cursor_alert_id,
    )


@router.patch("/{source_id}")
async def update_source(
    _key: Annotated[None, Depends(require_management_key)],
    source_id: UUID,
    source: schema.EventSourceUpdate,
    conn: Annotated[ConnectionContext, Depends(get_async_transaction)],
) -> schema.EventSourceSummary:
    return await util.update_source(
        conn=conn,
        source_id=source_id,
        is_active=source.is_active,
    )


@router.post("/{source_id}/api-key")
async def rotate_source_api_key(
    _key: Annotated[None, Depends(require_management_key)],
    source_id: UUID,
    response: Response,
    conn: Annotated[ConnectionContext, Depends(get_async_transaction)],
) -> schema.EventSourceApiKey:
    response.headers["Cache-Control"] = "no-store"

    return await util.rotate_source_api_key(
        conn=conn,
        source_id=source_id,
    )
