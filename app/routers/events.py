from json import dumps
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.async_queries import (
    get_webhook_delivery_for_replay,
    insert_event,
    list_recent_events,
    replay_webhook_delivery,
)
from app.auth import require_collection_key, require_management_key
from app.database import get_database_engine
from app.err import (
    INSUFFICIENT_API_KEY_PERMISSIONS,
    INVALID_API_KEY,
    WEBHOOK_DELIVERY_NOT_FAILED,
    WEBHOOK_DELIVERY_NOT_FOUND,
)
from app.schemas import EventCreate, EventSummary

router = APIRouter(prefix="/v1")


@router.post(
    "/collect",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    dependencies=[Depends(require_collection_key)],
    responses={
        401: {"description": INVALID_API_KEY},
        403: {"description": INSUFFICIENT_API_KEY_PERMISSIONS},
    },
)
async def collect(event: EventCreate, request: Request) -> Response:
    engine = get_database_engine(request.app)
    async with engine.begin() as connection:
        await insert_event(
            connection,
            event_id=event.event_id,
            event_type=event.event_type,
            occurred_at=event.occurred_at,
            payload=dumps(event.payload, allow_nan=False),
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/events",
    dependencies=[Depends(require_management_key)],
    responses={
        401: {"description": INVALID_API_KEY},
        403: {"description": INSUFFICIENT_API_KEY_PERMISSIONS},
    },
)
async def list_events(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    delivery_status: Annotated[
        Literal["all", "pending", "delivered", "failed"], Query()
    ] = "all",
) -> list[EventSummary]:
    engine = get_database_engine(request.app)
    async with engine.connect() as connection:
        result = await list_recent_events(
            connection, limit=limit, delivery_status=delivery_status
        )
        return [
            EventSummary.model_validate(row, from_attributes=True)
            for row in result.all()
        ]


@router.post(
    "/events/{event_id}/replay",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    dependencies=[Depends(require_management_key)],
    responses={
        401: {"description": INVALID_API_KEY},
        403: {"description": INSUFFICIENT_API_KEY_PERMISSIONS},
        404: {"description": WEBHOOK_DELIVERY_NOT_FOUND},
        409: {"description": WEBHOOK_DELIVERY_NOT_FAILED},
    },
)
async def replay_event(event_id: UUID, request: Request) -> Response:
    engine = get_database_engine(request.app)

    async with engine.begin() as connection:
        result = await get_webhook_delivery_for_replay(
            connection,
            event_id=event_id,
        )
        delivery = next(result.all(), None)

        if delivery is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=WEBHOOK_DELIVERY_NOT_FOUND,
            )

        if delivery.status != "failed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=WEBHOOK_DELIVERY_NOT_FAILED,
            )

        result = await replay_webhook_delivery(
            connection,
            event_id=event_id,
        )

        if next(result.all(), None) is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=WEBHOOK_DELIVERY_NOT_FAILED,
            )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
