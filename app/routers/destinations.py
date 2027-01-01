from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app import schemas as schema
from app.auth import require_management_key
from app.database import (
    ConnectionContext,
    get_async_connection,
    get_async_transaction,
)
from app.utils import destinations as util

router = APIRouter(prefix="/v1/destinations", tags=["destinations"])


@router.post("", status_code=201)
async def create_destination(
    _key: Annotated[None, Depends(require_management_key)],
    destination: schema.WebhookDestinationCreate,
    conn: Annotated[ConnectionContext, Depends(get_async_transaction)],
) -> schema.WebhookDestination:
    return await util.create_destination(
        conn=conn,
        name=destination.name,
        url=str(destination.url),
    )


@router.get("")
async def list_destinations(
    _key: Annotated[None, Depends(require_management_key)],
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
) -> list[schema.WebhookDestination]:
    return await util.list_destinations(conn=conn, limit=limit, offset=offset)


@router.patch("/{name}")
async def update_destination(
    _key: Annotated[None, Depends(require_management_key)],
    name: Annotated[str, Path(max_length=100, pattern=r"^[a-z][a-z0-9_-]*$")],
    destination: schema.WebhookDestinationUpdate,
    conn: Annotated[ConnectionContext, Depends(get_async_transaction)],
) -> schema.WebhookDestination:
    return await util.update_destination(
        conn=conn,
        name=name,
        url=str(destination.url) if destination.url is not None else None,
        is_active=destination.is_active,
    )
