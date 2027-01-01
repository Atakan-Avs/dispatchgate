from app.async_queries import (
    create_webhook_destination,
    list_webhook_destinations,
    update_webhook_destination,
)
from app.database import ConnectionContext
from app.err import (
    WebhookDestinationAlreadyExistsError,
    WebhookDestinationNotFoundError,
)
from app.schemas import WebhookDestination


async def create_destination(
    conn: ConnectionContext, name: str, url: str
) -> WebhookDestination:
    async with conn as connection:
        result = await create_webhook_destination(connection, name=name, url=url)
        row = next(result.all(), None)

        if row is None:
            raise WebhookDestinationAlreadyExistsError()

        return WebhookDestination.model_validate(row, from_attributes=True)


async def list_destinations(
    conn: ConnectionContext, limit: int, offset: int
) -> list[WebhookDestination]:
    async with conn as connection:
        result = await list_webhook_destinations(connection, limit=limit, offset=offset)
        return [
            WebhookDestination.model_validate(row, from_attributes=True)
            for row in result.all()
        ]


async def update_destination(
    conn: ConnectionContext, name: str, url: str | None, is_active: bool | None
) -> WebhookDestination:
    async with conn as connection:
        result = await update_webhook_destination(
            connection, name=name, url=url, is_active=is_active
        )
        row = next(result.all(), None)

        if row is None:
            raise WebhookDestinationNotFoundError()

        return WebhookDestination.model_validate(row, from_attributes=True)
