from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

MANAGEMENT_HEADERS = {"X-API-Key": "m" * 43}
SOURCE_KEY = "s" * 43
START_MINUTE = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def analysis_sources(database: Engine) -> Iterator[tuple[UUID, UUID, UUID]]:
    source_id, other_id, empty_id = uuid4(), uuid4(), uuid4()
    identifiers = (source_id, other_id, empty_id)

    with database.connect() as connection:
        assert tuple(
            connection.execute(text("SELECT current_database(), current_user")).one()
        ) == ("dispatchgate_test", "dispatchgate_test")

    try:
        with database.begin() as connection:
            for identifier in identifiers:
                connection.execute(
                    text("""
                        INSERT INTO event_sources (
                            source_id, name, is_active, api_key_hash
                        )
                        VALUES (
                            :source_id, :name, :is_active, :api_key_hash
                        )
                    """),
                    {
                        "source_id": identifier,
                        "name": f"test-{identifier.hex}",
                        "is_active": identifier != source_id,
                        "api_key_hash": (
                            sha256(SOURCE_KEY.encode("ascii")).hexdigest()
                            if identifier == other_id
                            else None
                        ),
                    },
                )

            for identifier, count in ((source_id, 30), (other_id, 1)):
                for index in range(count):
                    is_anomaly = index % 2 == 0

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
                            "event_count": 0 if is_anomaly else 100,
                            "score": 0.9 if is_anomaly else 0.1,
                            "is_anomaly": is_anomaly,
                            "model_hash": "a" * 64,
                        },
                    )

        yield identifiers
    finally:
        with database.begin() as connection:
            for identifier in identifiers:
                connection.execute(
                    text("""
                        DELETE FROM event_source_analyses
                        WHERE source_id = :source_id
                    """),
                    {"source_id": identifier},
                )
                connection.execute(
                    text("""
                        DELETE FROM event_sources
                        WHERE source_id = :source_id
                    """),
                    {"source_id": identifier},
                )


def test_list_source_analyses(
    client: TestClient,
    analysis_sources: tuple[UUID, UUID, UUID],
) -> None:
    source_id, other_id, _ = analysis_sources

    response = client.get(
        f"/v1/sources/{source_id}/analyses",
        headers=MANAGEMENT_HEADERS,
    )

    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 25
    assert [datetime.fromisoformat(row["minute"]) for row in rows] == [
        START_MINUTE + timedelta(minutes=index) for index in range(29, 4, -1)
    ]

    assert rows[0]["event_count"] == 100
    assert rows[0]["score"] == 0.1
    assert rows[0]["threshold"] == 0.5
    assert rows[0]["is_anomaly"] is False
    assert rows[0]["model_hash"] == "a" * 64
    assert datetime.fromisoformat(rows[0]["created_at"]).tzinfo is not None

    response = client.get(
        f"/v1/sources/{other_id}/analyses",
        headers=MANAGEMENT_HEADERS,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_list_source_analyses_cursor(
    client: TestClient,
    analysis_sources: tuple[UUID, UUID, UUID],
) -> None:
    source_id, _, _ = analysis_sources
    path = f"/v1/sources/{source_id}/analyses"

    first = client.get(
        path,
        headers=MANAGEMENT_HEADERS,
        params={"limit": 20},
    )
    assert first.status_code == 200
    first_rows = first.json()
    assert len(first_rows) == 20

    second = client.get(
        path,
        headers=MANAGEMENT_HEADERS,
        params={
            "limit": 20,
            "cursor_minute": first_rows[-1]["minute"],
        },
    )
    assert second.status_code == 200
    second_rows = second.json()
    assert len(second_rows) == 10

    assert [
        datetime.fromisoformat(row["minute"]) for row in first_rows + second_rows
    ] == [START_MINUTE + timedelta(minutes=index) for index in range(29, -1, -1)]

    last = client.get(
        path,
        headers=MANAGEMENT_HEADERS,
        params={"cursor_minute": second_rows[-1]["minute"]},
    )
    assert last.status_code == 200
    assert last.json() == []


@pytest.mark.parametrize("is_anomaly", [True, False])
def test_list_source_analyses_filter(
    client: TestClient,
    analysis_sources: tuple[UUID, UUID, UUID],
    is_anomaly: bool,
) -> None:
    source_id, _, _ = analysis_sources

    response = client.get(
        f"/v1/sources/{source_id}/analyses",
        headers=MANAGEMENT_HEADERS,
        params={"is_anomaly": str(is_anomaly).lower(), "limit": 100},
    )

    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 15
    assert all(row["is_anomaly"] is is_anomaly for row in rows)


def test_list_source_analyses_empty(
    client: TestClient,
    analysis_sources: tuple[UUID, UUID, UUID],
) -> None:
    _, _, empty_id = analysis_sources

    response = client.get(
        f"/v1/sources/{empty_id}/analyses",
        headers=MANAGEMENT_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == []


def test_list_source_analyses_unknown_source(client: TestClient) -> None:
    response = client.get(
        f"/v1/sources/{uuid4()}/analyses",
        headers=MANAGEMENT_HEADERS,
    )

    assert response.status_code == 404
    assert response.json()["code"] == "SRC1001"


@pytest.mark.parametrize(
    ("parameter", "value"),
    [
        ("limit", "0"),
        ("limit", "101"),
        ("is_anomaly", "invalid"),
        ("cursor_minute", "invalid"),
        ("cursor_minute", "2026-01-01T00:00:00"),
    ],
)
def test_list_source_analyses_invalid_parameters(
    client: TestClient,
    parameter: str,
    value: str,
) -> None:
    response = client.get(
        f"/v1/sources/{uuid4()}/analyses",
        headers=MANAGEMENT_HEADERS,
        params={parameter: value},
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", parameter]


@pytest.mark.parametrize(
    ("api_key", "status_code"),
    [
        (None, 401),
        ("invalid", 401),
        ("c" * 43, 403),
        (SOURCE_KEY, 401),
    ],
)
def test_list_source_analyses_authorization(
    client: TestClient,
    analysis_sources: tuple[UUID, UUID, UUID],
    api_key: str | None,
    status_code: int,
) -> None:
    _, other_id, _ = analysis_sources
    headers = {} if api_key is None else {"X-API-Key": api_key}

    response = client.get(
        f"/v1/sources/{other_id}/analyses",
        headers=headers,
    )

    assert response.status_code == status_code
