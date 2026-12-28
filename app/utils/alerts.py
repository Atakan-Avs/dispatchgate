from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncConnection

from app.async_queries import (
    insert_alert_notification,
    insert_event_source_alert,
    resolve_event_source_alert,
    update_event_source_alert,
)


async def open_or_extend_alert(
    connection: AsyncConnection, source_id: UUID, minute: datetime
) -> None:
    extended = await update_event_source_alert(
        connection,
        source_id=source_id,
        minute=minute,
    )
    if next(extended.all(), None) is not None:
        return

    alert_id = uuid4()
    await insert_event_source_alert(
        connection,
        alert_id=alert_id,
        source_id=source_id,
        minute=minute,
    )
    await insert_alert_notification(
        connection,
        notification_id=uuid4(),
        alert_id=alert_id,
        notification_type="opened",
    )


async def resolve_alert(
    connection: AsyncConnection, source_id: UUID, resolved_at: datetime
) -> None:
    resolved = await resolve_event_source_alert(
        connection,
        source_id=source_id,
        minute=resolved_at,
    )
    alert = next(resolved.all(), None)
    if alert is None:
        return

    await insert_alert_notification(
        connection,
        notification_id=uuid4(),
        alert_id=alert.alert_id,
        notification_type="resolved",
    )
