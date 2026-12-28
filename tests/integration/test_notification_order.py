import asyncio

import pytest
from sqlalchemy import Engine, text

from app.async_queries import claim_alert_notification
from app.database import create_database_engine


@pytest.fixture(autouse=True)
def resolved_alert(database: Engine) -> None:
    with database.begin() as connection:
        connection.execute(
            text("""
                WITH source AS (
                    INSERT INTO event_sources (source_id, name)
                    VALUES (gen_random_uuid(), 'alerted-source')
                    RETURNING source_id
                ), alert AS (
                    INSERT INTO event_source_alerts (
                        alert_id, source_id, started_at, last_anomaly_at, resolved_at
                    )
                    SELECT gen_random_uuid(), source_id,
                        '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z',
                        '2026-01-01T00:01:00Z'
                    FROM source
                    RETURNING alert_id
                )
                INSERT INTO alert_notifications (
                    notification_id, alert_id, notification_type, next_attempt_at
                )
                SELECT gen_random_uuid(), alert_id, notification_type, next_attempt_at
                FROM alert
                CROSS JOIN (
                    VALUES
                        ('resolved', CURRENT_TIMESTAMP - interval '2 minutes'),
                        ('opened', CURRENT_TIMESTAMP - interval '1 minute')
                ) AS notification(notification_type, next_attempt_at)
            """)
        )


def claim_type() -> str | None:
    async def run() -> str | None:
        engine = create_database_engine()
        try:
            async with engine.begin() as connection:
                result = await claim_alert_notification(connection, max_attempts=3)
                row = next(result.all(), None)
                return None if row is None else row.notification_type
        finally:
            await engine.dispose()

    return asyncio.run(run())


@pytest.mark.parametrize("outcome", ["delivered", "failed"])
def test_resolved_waits_for_opened(database: Engine, outcome: str) -> None:
    # "resolved" is due first, but "opened" has not been settled yet.
    assert claim_type() == "opened"
    assert claim_type() is None

    with database.begin() as connection:
        connection.execute(
            text("""
                UPDATE alert_notifications
                SET status = :outcome,
                    next_attempt_at = NULL,
                    delivered_at = CASE
                        WHEN :outcome = 'delivered' THEN CURRENT_TIMESTAMP
                    END,
                    failed_at = CASE
                        WHEN :outcome = 'failed' THEN CURRENT_TIMESTAMP
                    END
                WHERE notification_type = 'opened'
            """),
            {"outcome": outcome},
        )

    assert claim_type() == "resolved"
