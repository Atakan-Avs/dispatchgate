from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.async_queries import (
    create_event_source,
    get_event_source,
    list_event_sources,
    update_event_source_status,
)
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
    responses={
        409: {"description": EVENT_SOURCE_ALREADY_EXISTS},
    },
)
async def create_source(
    source: EventSourceCreate, request: Request
) -> EventSourceSummary:
    engine = get_database_engine(request.app)

    async with engine.begin() as connection:
        result = await create_event_source(
            connection,
            source_id=uuid4(),
            name=source.name,
        )
        row = next(result.all(), None)

        if row is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=EVENT_SOURCE_ALREADY_EXISTS,
            )

        return EventSourceSummary.model_validate(row, from_attributes=True)


@router.get("")
async def list_sources(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
) -> list[EventSourceSummary]:
    engine = get_database_engine(request.app)

    async with engine.connect() as connection:
        result = await list_event_sources(
            connection,
            limit=limit,
            offset=offset,
        )
        return [
            EventSourceSummary.model_validate(row, from_attributes=True)
            for row in result.all()
        ]


@router.get(
    "/{source_id}",
    responses={
        404: {"description": EVENT_SOURCE_NOT_FOUND},
    },
)
async def get_source(source_id: UUID, request: Request) -> EventSourceSummary:
    engine = get_database_engine(request.app)

    async with engine.connect() as connection:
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


@router.patch(
    "/{source_id}",
    responses={
        404: {"description": EVENT_SOURCE_NOT_FOUND},
    },
)
async def update_source(
    source_id: UUID,
    source: EventSourceUpdate,
    request: Request,
) -> EventSourceSummary:
    engine = get_database_engine(request.app)

    async with engine.begin() as connection:
        result = await update_event_source_status(
            connection,
            source_id=source_id,
            is_active=source.is_active,
        )
        row = next(result.all(), None)

        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=EVENT_SOURCE_NOT_FOUND,
            )

        return EventSourceSummary.model_validate(row, from_attributes=True)
