from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text


def create_event(client: TestClient) -> UUID:
    event_id = uuid4()

    response = client.post(
        "/v1/collect",
        headers={"X-API-Key": "c" * 43},
        json={
            "event_id": str(event_id),
            "event_type": "purchase",
            "occurred_at": "2026-12-12T12:00:00Z",
            "payload": {"amount_minor": 12990, "currency": "TRY"},
        },
    )

    assert response.status_code == 204
    return event_id


def test_replay_failed_delivery(client: TestClient, database: Engine) -> None:
    event_id = create_event(client)

    with database.begin() as connection:
        connection.execute(
            text("""
                UPDATE event_deliveries
                SET status = 'failed',
                    attempt_count = 3,
                    next_attempt_at = NULL,
                    last_error = 'HTTPStatusError',
                    last_http_status = 503,
                    failed_at = CURRENT_TIMESTAMP
                WHERE event_id = :event_id
                    AND destination = 'webhook'
            """),
            {"event_id": event_id},
        )

        original_event = connection.execute(
            text("SELECT * FROM events WHERE event_id = :event_id"),
            {"event_id": event_id},
        ).one()

    response = client.post(
        f"/v1/events/{event_id}/replay", headers={"X-API-Key": "m" * 43}
    )

    assert response.status_code == 204
    assert response.content == b""

    with database.connect() as connection:
        delivery = connection.execute(
            text("""
                SELECT status, attempt_count, replay_generation,
                    next_attempt_at <= CURRENT_TIMESTAMP AS ready,
                    last_error, last_http_status, failed_at
                FROM event_deliveries
                WHERE event_id = :event_id
                    AND destination = 'webhook'
            """),
            {"event_id": event_id},
        ).one()

        saved_event = connection.execute(
            text("SELECT * FROM events WHERE event_id = :event_id"),
            {"event_id": event_id},
        ).one()

        event_count = connection.execute(
            text("SELECT count(*) FROM events")
        ).scalar_one()

        delivery_count = connection.execute(
            text("SELECT count(*) FROM event_deliveries")
        ).scalar_one()

    assert delivery.status == "pending"
    assert delivery.attempt_count == 0
    assert delivery.replay_generation == 1
    assert delivery.ready is True
    assert delivery.last_error is None
    assert delivery.last_http_status is None
    assert delivery.failed_at is None
    assert saved_event == original_event
    assert event_count == 1
    assert delivery_count == 1


@pytest.mark.parametrize("delivery_status", ["pending", "delivered"])
def test_replay_rejects_non_failed_delivery(
    client: TestClient, database: Engine, delivery_status: str
) -> None:
    event_id = create_event(client)

    with database.begin() as connection:
        if delivery_status == "delivered":
            connection.execute(
                text("""
                    UPDATE event_deliveries
                    SET status = 'delivered',
                        attempt_count = 1,
                        next_attempt_at = NULL
                    WHERE event_id = :event_id
                        AND destination = 'webhook'
                """),
                {"event_id": event_id},
            )

        original_delivery = connection.execute(
            text("""
                SELECT * FROM event_deliveries
                WHERE event_id = :event_id
                    AND destination = 'webhook'
            """),
            {"event_id": event_id},
        ).one()

    response = client.post(
        f"/v1/events/{event_id}/replay", headers={"X-API-Key": "m" * 43}
    )

    assert response.status_code == 409

    with database.connect() as connection:
        saved_delivery = connection.execute(
            text("""
                SELECT * FROM event_deliveries
                WHERE event_id = :event_id
                    AND destination = 'webhook'
            """),
            {"event_id": event_id},
        ).one()

    assert saved_delivery == original_delivery


def test_replay_missing_event(client: TestClient) -> None:
    response = client.post(
        f"/v1/events/{uuid4()}/replay", headers={"X-API-Key": "m" * 43}
    )

    assert response.status_code == 404


def test_replay_missing_delivery(client: TestClient, database: Engine) -> None:
    event_id = create_event(client)

    with database.begin() as connection:
        connection.execute(
            text("""
                DELETE FROM event_deliveries
                WHERE event_id = :event_id
                    AND destination = 'webhook'
            """),
            {"event_id": event_id},
        )

    response = client.post(
        f"/v1/events/{event_id}/replay", headers={"X-API-Key": "m" * 43}
    )

    assert response.status_code == 404


def test_replay_invalid_event_id(client: TestClient) -> None:
    response = client.post(
        "/v1/events/invalid-uuid/replay", headers={"X-API-Key": "m" * 43}
    )

    assert response.status_code == 422
