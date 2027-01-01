from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

MANAGEMENT_HEADERS = {"X-API-Key": "m" * 43}
STARTED_AT = datetime(2026, 1, 1, tzinfo=UTC)


def create_event(client: TestClient) -> UUID:
    event_id = uuid4()

    response = client.post(
        "/v1/collect",
        headers={"X-API-Key": "c" * 43},
        json={
            "event_id": str(event_id),
            "event_type": "purchase",
            "occurred_at": "2026-01-01T00:00:00Z",
            "payload": {},
        },
    )

    assert response.status_code == 204
    return event_id


def insert_attempt(
    database: Engine,
    event_id: UUID,
    replay_generation: int,
    attempt_count: int,
    http_status: int | None,
    error_type: str | None,
) -> None:
    with database.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO event_delivery_attempts (
                    event_id, destination, replay_generation,
                    attempt_count, started_at, duration_ms,
                    is_successful, http_status, error_type
                )
                VALUES (
                    :event_id, 'webhook', :replay_generation,
                    :attempt_count, :started_at, 15,
                    :is_successful, :http_status, :error_type
                )
            """),
            {
                "event_id": event_id,
                "replay_generation": replay_generation,
                "attempt_count": attempt_count,
                "started_at": STARTED_AT
                + timedelta(hours=replay_generation, minutes=attempt_count),
                "is_successful": error_type is None,
                "http_status": http_status,
                "error_type": error_type,
            },
        )


@pytest.fixture
def event_id(client: TestClient, database: Engine) -> UUID:
    """Create an event that succeeded after a replay, and an unrelated one."""
    event_id = create_event(client)
    other_id = create_event(client)

    # Inserted out of order, so the response order must come from the query.
    insert_attempt(database, event_id, 1, 1, 200, None)
    insert_attempt(database, event_id, 0, 2, None, "TimeoutError")
    insert_attempt(database, event_id, 0, 1, 503, "HTTPStatusError")
    insert_attempt(database, other_id, 0, 1, 200, None)

    return event_id


def test_list_delivery_attempts(client: TestClient, event_id: UUID) -> None:
    response = client.get(
        f"/v1/events/{event_id}/attempts",
        headers=MANAGEMENT_HEADERS,
    )

    assert response.status_code == 200
    rows = response.json()

    assert [
        (
            row["replay_generation"],
            row["attempt_count"],
            row["is_successful"],
            row["http_status"],
            row["error_type"],
        )
        for row in rows
    ] == [
        (0, 1, False, 503, "HTTPStatusError"),
        (0, 2, False, None, "TimeoutError"),
        (1, 1, True, 200, None),
    ]
    assert datetime.fromisoformat(rows[0]["started_at"]) == STARTED_AT + timedelta(
        minutes=1
    )
    assert rows[0]["duration_ms"] == 15


def test_list_delivery_attempts_pagination(client: TestClient, event_id: UUID) -> None:
    path = f"/v1/events/{event_id}/attempts"

    pages = [
        client.get(
            path,
            headers=MANAGEMENT_HEADERS,
            params={"limit": 2, "offset": offset},
        ).json()
        for offset in (0, 2, 4)
    ]

    assert [
        [(row["replay_generation"], row["attempt_count"]) for row in page]
        for page in pages
    ] == [[(0, 1), (0, 2)], [(1, 1)], []]


def test_list_delivery_attempts_empty(client: TestClient) -> None:
    response = client.get(
        f"/v1/events/{create_event(client)}/attempts",
        headers=MANAGEMENT_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == []


def test_list_delivery_attempts_unknown_event(client: TestClient) -> None:
    response = client.get(
        f"/v1/events/{uuid4()}/attempts",
        headers=MANAGEMENT_HEADERS,
    )

    assert response.status_code == 404
    assert response.json()["code"] == "EVT1001"
