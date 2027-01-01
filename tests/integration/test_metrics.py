from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

THREE_HOURS = 3 * 60 * 60


def read_metrics(client: TestClient) -> dict[str, float]:
    response = client.get("/metrics", headers={"X-API-Key": "m" * 43})

    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("text/plain; version=0.0.4")

    samples = [
        line.split(" ")
        for line in response.text.splitlines()
        if not line.startswith("#")
    ]
    return {name: float(value) for name, value in samples}


def add_delivery(database: Engine, status: str, due_in_seconds: int | None) -> None:
    with database.begin() as connection:
        connection.execute(
            text("""
                WITH event AS (
                    INSERT INTO events (event_id, event_type, occurred_at, payload)
                    VALUES (:event_id, 'purchase', CURRENT_TIMESTAMP, '{}')
                    RETURNING event_id
                )
                INSERT INTO event_deliveries (
                    event_id, destination, status, next_attempt_at
                )
                SELECT
                    event_id, 'webhook', :status,
                    CURRENT_TIMESTAMP
                        + CAST(:due_in_seconds AS integer) * INTERVAL '1 second'
                FROM event
            """),
            {
                "event_id": uuid4(),
                "status": status,
                "due_in_seconds": due_in_seconds,
            },
        )


def test_metrics_without_deliveries(client: TestClient) -> None:
    assert read_metrics(client) == {
        "dispatchgate_pending_deliveries": 0,
        "dispatchgate_oldest_delivery_delay_seconds": 0,
    }


def test_metrics_report_oldest_delay(client: TestClient, database: Engine) -> None:
    add_delivery(database, "pending", -THREE_HOURS)
    add_delivery(database, "pending", -10)
    add_delivery(database, "delivered", None)

    metrics = read_metrics(client)

    assert metrics["dispatchgate_pending_deliveries"] == 2
    assert metrics["dispatchgate_oldest_delivery_delay_seconds"] == pytest.approx(
        THREE_HOURS, abs=30
    )


def test_metrics_ignore_scheduled_retry_delay(
    client: TestClient, database: Engine
) -> None:
    add_delivery(database, "pending", 60 * 60)

    assert read_metrics(client) == {
        "dispatchgate_pending_deliveries": 1,
        "dispatchgate_oldest_delivery_delay_seconds": 0,
    }
