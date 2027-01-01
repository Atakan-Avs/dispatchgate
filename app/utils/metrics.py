from app.async_queries import get_delivery_metrics
from app.database import ConnectionContext

# Prometheus text format: https://prometheus.io/docs/instrumenting/exposition_formats/
DELIVERY_METRICS = """\
# HELP dispatchgate_pending_deliveries Webhook deliveries that are not finished.
# TYPE dispatchgate_pending_deliveries gauge
dispatchgate_pending_deliveries {pending_count}
# HELP dispatchgate_oldest_delivery_delay_seconds How late the most overdue webhook delivery is.
# TYPE dispatchgate_oldest_delivery_delay_seconds gauge
dispatchgate_oldest_delivery_delay_seconds {oldest_delay_seconds}
"""


async def get_metrics(conn: ConnectionContext) -> str:
    async with conn as connection:
        result = await get_delivery_metrics(connection)
        row = next(result.all())

    return DELIVERY_METRICS.format(
        pending_count=row.pending_count,
        oldest_delay_seconds=row.oldest_delay_seconds,
    )
