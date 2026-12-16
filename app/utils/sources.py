from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncEngine

from app.async_queries import (
    create_event_source,
    get_event_source,
    list_event_sources,
    update_event_source_status,
)
from app.err import EVENT_SOURCE_ALREADY_EXISTS, EVENT_SOURCE_NOT_FOUND
from app.schemas import EventSourceSummary


async def create_source(engine: AsyncEngine, name: str) -> EventSourceSummary:
    async with engine.begin() as connection:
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
    engine: AsyncEngine, limit: int, offset: int
) -> list[EventSourceSummary]:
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


async def get_source(engine: AsyncEngine, source_id: UUID) -> EventSourceSummary:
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


async def update_source(
    engine: AsyncEngine, source_id: UUID, is_active: bool
) -> EventSourceSummary:
    async with engine.begin() as connection:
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
