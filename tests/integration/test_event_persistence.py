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


@pytest.mark.parametrize(
    "change",
    [
        {"event_type": "refund"},
        {"occurred_at": "2026-12-12T12:00:01Z"},
        {"payload": {"amount_minor": 1}},
    ],
)
def test_collect_rejects_reused_event_id(
    client: TestClient, change: dict[str, object]
) -> None:
    event: dict[str, object] = {
        "event_id": str(uuid4()),
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {"amount_minor": 12990},
    }
    headers = {"X-API-Key": "c" * 43}

    assert client.post("/v1/collect", json=event, headers=headers).status_code == 204

    response = client.post("/v1/collect", json=event | change, headers=headers)

    assert response.status_code == 409
    assert response.json()["code"] == "EVT1003"


def test_collect_rejects_event_id_of_another_source(client: TestClient) -> None:
    management = {"X-API-Key": "m" * 43}
    source = client.post(
        "/v1/sources", json={"name": "other-source"}, headers=management
    ).json()
    api_key = client.post(
        f"/v1/sources/{source['source_id']}/api-key", headers=management
    ).json()["api_key"]
    event: dict[str, object] = {
        "event_id": str(uuid4()),
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {},
    }

    statuses = [
        client.post("/v1/collect", json=event, headers={"X-API-Key": key}).status_code
        for key in (api_key, api_key, "c" * 43)
    ]

    assert statuses == [204, 204, 409]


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
