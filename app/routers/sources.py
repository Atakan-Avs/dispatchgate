from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status

from app.auth import require_management_key
from app.database import get_database_engine
from app.err import (
    EVENT_SOURCE_ALREADY_EXISTS,
    EVENT_SOURCE_NOT_FOUND,
    INSUFFICIENT_API_KEY_PERMISSIONS,
    INVALID_API_KEY,
)
from app.schemas import (
    EventSourceCreate,
    EventSourceSummary,
    EventSourceUpdate,
)
from app.utils import sources as utils

router = APIRouter(
    prefix="/v1/sources",
    tags=["sources"],
    dependencies=[Depends(require_management_key)],
    responses={
        401: {"description": INVALID_API_KEY},
        403: {"description": INSUFFICIENT_API_KEY_PERMISSIONS},
    },
)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": EVENT_SOURCE_ALREADY_EXISTS}},
)
async def create_source(
    source: EventSourceCreate, request: Request
) -> EventSourceSummary:
    engine = get_database_engine(request.app)
    return await utils.create_source(engine, source.name)


@router.get("")
async def list_sources(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
) -> list[EventSourceSummary]:
    engine = get_database_engine(request.app)
    return await utils.list_sources(engine, limit, offset)


@router.get(
    "/{source_id}",
    responses={404: {"description": EVENT_SOURCE_NOT_FOUND}},
)
async def get_source(source_id: UUID, request: Request) -> EventSourceSummary:
    engine = get_database_engine(request.app)
    return await utils.get_source(engine, source_id)


@router.patch(
    "/{source_id}",
    responses={404: {"description": EVENT_SOURCE_NOT_FOUND}},
)
async def update_source(
    source_id: UUID,
    source: EventSourceUpdate,
    request: Request,
) -> EventSourceSummary:
    engine = get_database_engine(request.app)
    return await utils.update_source(engine, source_id, source.is_active)
