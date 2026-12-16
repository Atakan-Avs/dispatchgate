from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError


def test_collect_persists_event(client: TestClient) -> None:
    event_id = str(uuid4())
    event = {
        "event_id": event_id,
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {"amount_minor": 12990, "currency": "TRY"},
    }

    response = client.post("/v1/collect", json=event, headers={"X-API-Key": "c" * 43})

    assert response.status_code == 204

    response = client.get("/v1/events", headers={"X-API-Key": "m" * 43})

    assert response.status_code == 200

    events = response.json()
    saved_event = next(item for item in events if item["event_id"] == event_id)

    assert saved_event["event_type"] == "purchase"
    assert saved_event["delivery_status"] == "pending"
    assert saved_event["attempt_count"] == 0
    assert saved_event["next_attempt_at"] is not None
    assert saved_event["last_error"] is None
    assert saved_event["last_http_status"] is None
    assert saved_event["failed_at"] is None


def test_collect_does_not_duplicate_event(client: TestClient, database: Engine) -> None:
    event_id = str(uuid4())
    event = {
        "event_id": event_id,
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {"amount_minor": 12990, "currency": "TRY"},
    }

    first_response = client.post(
        "/v1/collect", json=event, headers={"X-API-Key": "c" * 43}
    )
    second_response = client.post(
        "/v1/collect", json=event, headers={"X-API-Key": "c" * 43}
    )

    assert first_response.status_code == 204
    assert second_response.status_code == 204

    with database.connect() as connection:
        event_count = connection.execute(
            text("SELECT count(*) FROM events WHERE event_id = :event_id"),
            {"event_id": event_id},
        ).scalar_one()

        delivery_count = connection.execute(
            text("SELECT count(*) FROM event_deliveries WHERE event_id = :event_id"),
            {"event_id": event_id},
        ).scalar_one()

    assert event_count == 1
    assert delivery_count == 1


def test_collect_handles_concurrent_duplicates(
    client: TestClient, database: Engine
) -> None:
    event_id = str(uuid4())
    event = {
        "event_id": event_id,
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {"amount_minor": 12990, "currency": "TRY"},
    }

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = [
            executor.submit(
                client.post,
                "/v1/collect",
                json=event,
                headers={"X-API-Key": "c" * 43},
            )
            for _ in range(10)
        ]
        responses = [future.result() for future in futures]
    assert all(response.status_code == 204 for response in responses)

    with database.connect() as connection:
        event_count = connection.execute(
            text("SELECT count(*) FROM events WHERE event_id = :event_id"),
            {"event_id": event_id},
        ).scalar_one()

        delivery_count = connection.execute(
            text("SELECT count(*) FROM event_deliveries WHERE event_id = :event_id"),
            {"event_id": event_id},
        ).scalar_one()

    assert event_count == 1
    assert delivery_count == 1


def test_event_transaction_rolls_back(database: Engine) -> None:
    event_id = str(uuid4())

    with pytest.raises(IntegrityError, match="ck_event_deliveries_status"):
        with database.begin() as connection:
            connection.execute(
                text("""
                    INSERT INTO events (
                        event_id, event_type, occurred_at, payload
                    )
                    VALUES (
                        :event_id, 'purchase', :occurred_at, '{}'
                    )
                """),
                {
                    "event_id": event_id,
                    "occurred_at": datetime.now(UTC),
                },
            )

            connection.execute(
                text("""
                    INSERT INTO event_deliveries (
                        event_id, destination, status, next_attempt_at
                    )
                    VALUES (
                        :event_id, 'webhook', 'invalid', NULL
                    )
                """),
                {"event_id": event_id},
            )

    with database.connect() as connection:
        event_count = connection.execute(
            text("SELECT count(*) FROM events WHERE event_id = :event_id"),
            {"event_id": event_id},
        ).scalar_one()

        delivery_count = connection.execute(
            text("SELECT count(*) FROM event_deliveries WHERE event_id = :event_id"),
            {"event_id": event_id},
        ).scalar_one()

    assert event_count == 0
    assert delivery_count == 0
