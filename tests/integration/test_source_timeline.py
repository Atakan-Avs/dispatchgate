from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

MANAGEMENT_HEADERS = {"X-API-Key": "m" * 43}
START_MINUTE = datetime(2026, 1, 1, tzinfo=UTC)


def test_source_timeline(client: TestClient, database: Engine) -> None:
    source_id, other_id = uuid4(), uuid4()

    try:
        with database.begin() as connection:
            for identifier in (source_id, other_id):
                connection.execute(
                    text("""
                        INSERT INTO event_sources (source_id, name)
                        VALUES (:source_id, :name)
                    """),
                    {
                        "source_id": identifier,
                        "name": f"test-{identifier.hex}",
                    },
                )

            for identifier, seconds in (
                (source_id, -1),
                (source_id, 0),
                (source_id, 59),
                (source_id, 120),
                (source_id, 240),
                (other_id, 0),
            ):
                received_at = START_MINUTE + timedelta(seconds=seconds)

                connection.execute(
                    text("""
                        INSERT INTO events (
                            event_id, event_type, occurred_at,
                            received_at, payload, source_id
                        )
                        VALUES (
                            :event_id, 'page_view', :received_at,
                            :received_at, '{}', :source_id
                        )
                    """),
                    {
                        "event_id": uuid4(),
                        "received_at": received_at,
                        "source_id": identifier,
                    },
                )

            for identifier, index, count, is_anomaly in (
                (source_id, 0, 1, False),
                (source_id, 1, 0, True),
                (other_id, 2, 1, True),
            ):
                connection.execute(
                    text("""
                        INSERT INTO event_source_analyses (
                            source_id, minute, event_count, score,
                            threshold, is_anomaly, model_hash
                        )
                        VALUES (
                            :source_id, :minute, :event_count, :score,
                            0.5, :is_anomaly, :model_hash
                        )
                    """),
                    {
                        "source_id": identifier,
                        "minute": START_MINUTE + timedelta(minutes=index),
                        "event_count": count,
                        "score": 0.9 if is_anomaly else 0.1,
                        "is_anomaly": is_anomaly,
                        "model_hash": "a" * 64,
                    },
                )

        params = {
            "start_at": START_MINUTE.isoformat(),
            "end_at": (START_MINUTE + timedelta(minutes=4)).isoformat(),
        }

        response = client.get(
            f"/v1/sources/{source_id}/timeline",
            headers=MANAGEMENT_HEADERS,
            params=params,
        )

        assert response.status_code == 200
        rows = response.json()

        assert len(rows) == 4
        assert [datetime.fromisoformat(row["minute"]) for row in rows] == [
            START_MINUTE + timedelta(minutes=index) for index in range(4)
        ]
        assert [row["event_count"] for row in rows] == [2, 0, 1, 0]
        assert [row["analyzed_event_count"] for row in rows] == [1, 0, None, None]
        assert [row["is_anomaly"] for row in rows] == [False, True, None, None]

        response = client.get(
            f"/v1/sources/{source_id}/traffic",
            headers=MANAGEMENT_HEADERS,
            params=params,
        )

        assert response.status_code == 200
        assert response.json() == [
            {
                "minute": row["minute"],
                "event_count": row["event_count"],
                "rejected_count": 0,
            }
            for row in rows
        ]

    finally:
        with database.begin() as connection:
            for identifier in (source_id, other_id):
                for table in (
                    "event_source_analyses",
                    "events",
                    "event_sources",
                ):
                    connection.execute(
                        text(f"DELETE FROM {table} WHERE source_id = :source_id"),
                        {"source_id": identifier},
                    )


def test_source_timeline_unknown_source(client: TestClient) -> None:
    response = client.get(
        f"/v1/sources/{uuid4()}/timeline",
        headers=MANAGEMENT_HEADERS,
        params={
            "start_at": "2026-01-01T00:00:00Z",
            "end_at": "2026-01-01T01:00:00Z",
        },
    )

    assert response.status_code == 404
    assert response.json()["code"] == "SRC1001"


@pytest.mark.parametrize(
    ("start_at", "end_at"),
    [
        ("2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z"),
        ("2026-01-01T01:00:00Z", "2026-01-01T00:00:00Z"),
        ("2026-01-01T00:00:00Z", "2026-01-02T00:01:00Z"),
        ("2026-01-01T00:00:01Z", "2026-01-01T01:00:00Z"),
        ("2026-01-01T00:00:00Z", "2026-01-01T01:00:01Z"),
        ("2026-01-01T00:00:00.001Z", "2026-01-01T01:00:00Z"),
    ],
)
def test_source_timeline_invalid_range(
    client: TestClient,
    start_at: str,
    end_at: str,
) -> None:
    response = client.get(
        f"/v1/sources/{uuid4()}/timeline",
        headers=MANAGEMENT_HEADERS,
        params={"start_at": start_at, "end_at": end_at},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "SRC1003"


@pytest.mark.parametrize(
    ("api_key", "status_code"),
    [
        (None, 401),
        ("invalid", 401),
        ("c" * 43, 403),
    ],
)
def test_source_timeline_authorization(
    client: TestClient,
    api_key: str | None,
    status_code: int,
) -> None:
    headers = {} if api_key is None else {"X-API-Key": api_key}

    response = client.get(
        f"/v1/sources/{uuid4()}/timeline",
        headers=headers,
        params={
            "start_at": "2026-01-01T00:00:00Z",
            "end_at": "2026-01-01T01:00:00Z",
        },
    )

    assert response.status_code == status_code


def test_source_timeline_full_day(
    client: TestClient,
    database: Engine,
) -> None:
    source_id = uuid4()

    try:
        with database.begin() as connection:
            connection.execute(
                text("""
                    INSERT INTO event_sources (source_id, name)
                    VALUES (:source_id, :name)
                """),
                {
                    "source_id": source_id,
                    "name": f"test-{source_id.hex}",
                },
            )

        response = client.get(
            f"/v1/sources/{source_id}/timeline",
            headers=MANAGEMENT_HEADERS,
            params={
                "start_at": "2026-01-01T03:00:00+03:00",
                "end_at": "2026-01-02T03:00:00+03:00",
            },
        )

        assert response.status_code == 200
        rows = response.json()

        assert len(rows) == 1440
        assert [datetime.fromisoformat(row["minute"]) for row in rows] == [
            START_MINUTE + timedelta(minutes=index) for index in range(1440)
        ]
        assert all(row["event_count"] == 0 for row in rows)
        assert all(row["analyzed_event_count"] is None for row in rows)
        assert all(row["is_anomaly"] is None for row in rows)

    finally:
        with database.begin() as connection:
            connection.execute(
                text("""
                    DELETE FROM event_sources
                    WHERE source_id = :source_id
                """),
                {"source_id": source_id},
            )
