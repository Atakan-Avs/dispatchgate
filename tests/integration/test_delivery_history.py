import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import URL, AsyncClient, MockTransport, Request, Response
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from app.async_queries import claim_webhook_delivery
from app.database import create_database_engine
from app.webhook_worker import deliver_one


@pytest.mark.parametrize(
    ("status_code", "expected_error", "expected_result"),
    [
        (201, None, 0),
        (503, "HTTPStatusError", 1),
        (600, "HTTPStatusError", 1),
        (999, "HTTPStatusError", 1),
        (None, "TimeoutError", 1),
    ],
)
def test_delivery_attempt_history(
    client: TestClient,
    database: Engine,
    status_code: int | None,
    expected_error: str | None,
    expected_result: int,
) -> None:
    event_id = str(uuid4())

    assert (
        client.post(
            "/v1/collect",
            json={
                "event_id": event_id,
                "event_type": "purchase",
                "occurred_at": "2026-12-20T10:00:00Z",
                "payload": {},
            },
            headers={"X-API-Key": "c" * 43},
        ).status_code
        == 204
    )

    def handler(request: Request) -> Response:
        assert request.headers["Idempotency-Key"] == event_id

        if status_code is None:
            raise TimeoutError

        return Response(status_code)

    async def run() -> int | None:
        engine = create_database_engine()

        try:
            async with AsyncClient(transport=MockTransport(handler)) as http_client:
                return await deliver_one(
                    engine,
                    http_client,
                    URL("https://example.test/webhook"),
                )
        finally:
            await engine.dispose()

    before = datetime.now(UTC)
    assert asyncio.run(run()) == expected_result
    after = datetime.now(UTC)

    with database.connect() as connection:
        attempt = connection.execute(
            text("""
                SELECT *
                FROM event_delivery_attempts
                WHERE event_id = :event_id
            """),
            {"event_id": event_id},
        ).one()

    assert str(attempt.event_id) == event_id
    assert attempt.destination == "webhook"
    assert attempt.replay_generation == 0
    assert attempt.attempt_count == 1
    assert before <= attempt.started_at <= after
    assert attempt.duration_ms >= 0
    assert attempt.is_successful == (expected_result == 0)
    assert attempt.http_status == status_code
    assert attempt.error_type == expected_error


def test_delivery_history_survives_replay(client: TestClient, database: Engine) -> None:
    event_id = str(uuid4())

    assert (
        client.post(
            "/v1/collect",
            json={
                "event_id": event_id,
                "event_type": "purchase",
                "occurred_at": "2026-12-20T10:00:00Z",
                "payload": {},
            },
            headers={"X-API-Key": "c" * 43},
        ).status_code
        == 204
    )

    responses = iter([503, 503, 503, 200])

    def handler(request: Request) -> Response:
        assert request.headers["Idempotency-Key"] == event_id
        return Response(next(responses))

    async def run() -> int | None:
        engine = create_database_engine()

        try:
            async with AsyncClient(transport=MockTransport(handler)) as http_client:
                return await deliver_one(
                    engine,
                    http_client,
                    URL("https://example.test/webhook"),
                )
        finally:
            await engine.dispose()

    for attempt_count in range(1, 4):
        assert asyncio.run(run()) == 1

        if attempt_count < 3:
            with database.begin() as connection:
                connection.execute(
                    text("""
                        UPDATE event_deliveries
                        SET next_attempt_at = CURRENT_TIMESTAMP
                        WHERE event_id = :event_id
                            AND destination = 'webhook'
                            AND status = 'pending'
                    """),
                    {"event_id": event_id},
                )

    with database.connect() as connection:
        delivery = connection.execute(
            text("""
                SELECT status, attempt_count, replay_generation
                FROM event_deliveries
                WHERE event_id = :event_id
                    AND destination = 'webhook'
            """),
            {"event_id": event_id},
        ).one()

        original_history = connection.execute(
            text("""
                SELECT *
                FROM event_delivery_attempts
                WHERE event_id = :event_id
                ORDER BY replay_generation, attempt_count
            """),
            {"event_id": event_id},
        ).all()

    assert tuple(delivery) == ("failed", 3, 0)
    assert len(original_history) == 3

    assert (
        client.post(
            f"/v1/events/{event_id}/replay",
            headers={"X-API-Key": "m" * 43},
        ).status_code
        == 204
    )

    assert asyncio.run(run()) == 0

    with database.connect() as connection:
        history = connection.execute(
            text("""
                SELECT *
                FROM event_delivery_attempts
                WHERE event_id = :event_id
                ORDER BY replay_generation, attempt_count
            """),
            {"event_id": event_id},
        ).all()

        delivery = connection.execute(
            text("""
                SELECT status, attempt_count, replay_generation
                FROM event_deliveries
                WHERE event_id = :event_id
                    AND destination = 'webhook'
            """),
            {"event_id": event_id},
        ).one()

    assert tuple(delivery) == ("delivered", 1, 1)
    assert len(history) == 4
    assert history[:3] == original_history

    assert [
        (
            attempt.replay_generation,
            attempt.attempt_count,
            attempt.is_successful,
            attempt.http_status,
            attempt.error_type,
        )
        for attempt in history
    ] == [
        (0, 1, False, 503, "HTTPStatusError"),
        (0, 2, False, 503, "HTTPStatusError"),
        (0, 3, False, 503, "HTTPStatusError"),
        (1, 1, True, 200, None),
    ]


@pytest.mark.parametrize("status_code", [200, 503])
def test_stale_claim_does_not_record_history(
    client: TestClient, database: Engine, status_code: int
) -> None:
    event_id = str(uuid4())

    assert (
        client.post(
            "/v1/collect",
            json={
                "event_id": event_id,
                "event_type": "purchase",
                "occurred_at": "2026-12-20T10:00:00Z",
                "payload": {},
            },
            headers={"X-API-Key": "c" * 43},
        ).status_code
        == 204
    )

    async def run() -> int | None:
        engine = create_database_engine()

        async def handler(request: Request) -> Response:
            assert request.headers["Idempotency-Key"] == event_id

            with database.begin() as connection:
                connection.execute(
                    text("""
                        UPDATE event_deliveries
                        SET next_attempt_at = CURRENT_TIMESTAMP
                        WHERE event_id = :event_id
                            AND destination = 'webhook'
                            AND attempt_count = 1
                    """),
                    {"event_id": event_id},
                )

            async with engine.begin() as connection:
                result = await claim_webhook_delivery(connection, max_attempts=3)
                second_claim = next(result.all())

            assert str(second_claim.event_id) == event_id
            assert second_claim.attempt_count == 2
            assert second_claim.replay_generation == 0

            return Response(status_code)

        try:
            async with AsyncClient(transport=MockTransport(handler)) as http_client:
                return await deliver_one(
                    engine,
                    http_client,
                    URL("https://example.test/webhook"),
                )
        finally:
            await engine.dispose()

    assert asyncio.run(run()) == 1

    with database.connect() as connection:
        delivery = connection.execute(
            text("""
                SELECT status, attempt_count, replay_generation,
                    last_error, last_http_status, failed_at,
                    next_attempt_at > CURRENT_TIMESTAMP AS claimed
                FROM event_deliveries
                WHERE event_id = :event_id
                    AND destination = 'webhook'
            """),
            {"event_id": event_id},
        ).one()

        history_count = connection.execute(
            text("""
                SELECT count(*)
                FROM event_delivery_attempts
                WHERE event_id = :event_id
            """),
            {"event_id": event_id},
        ).scalar_one()

    assert tuple(delivery) == ("pending", 2, 0, None, None, None, True)
    assert history_count == 0


@pytest.mark.parametrize("status_code", [200, 503])
def test_history_insert_failure_rolls_back_delivery(
    client: TestClient, database: Engine, status_code: int
) -> None:
    event_id = str(uuid4())

    assert (
        client.post(
            "/v1/collect",
            json={
                "event_id": event_id,
                "event_type": "purchase",
                "occurred_at": "2026-12-20T10:00:00Z",
                "payload": {},
            },
            headers={"X-API-Key": "c" * 43},
        ).status_code
        == 204
    )

    async def run() -> None:
        engine = create_database_engine()

        def handler(request: Request) -> Response:
            assert request.headers["Idempotency-Key"] == event_id

            with database.begin() as connection:
                connection.execute(
                    text("""
                        INSERT INTO event_delivery_attempts (
                            event_id, destination, replay_generation,
                            attempt_count, started_at, duration_ms,
                            is_successful, http_status, error_type
                        )
                        VALUES (
                            :event_id, 'webhook', 0, 1,
                            CURRENT_TIMESTAMP, 10,
                            FALSE, 503, 'HTTPStatusError'
                        )
                    """),
                    {"event_id": event_id},
                )

            return Response(status_code)

        try:
            async with AsyncClient(transport=MockTransport(handler)) as http_client:
                with pytest.raises(IntegrityError, match="pk_event_delivery_attempts"):
                    await deliver_one(
                        engine,
                        http_client,
                        URL("https://example.test/webhook"),
                    )
        finally:
            await engine.dispose()

    asyncio.run(run())

    with database.connect() as connection:
        delivery = connection.execute(
            text("""
                SELECT status, attempt_count, replay_generation,
                    last_error, last_http_status, failed_at,
                    next_attempt_at > CURRENT_TIMESTAMP AS claimed
                FROM event_deliveries
                WHERE event_id = :event_id
                    AND destination = 'webhook'
            """),
            {"event_id": event_id},
        ).one()

        history = connection.execute(
            text("""
                SELECT attempt_count, is_successful,
                    http_status, error_type
                FROM event_delivery_attempts
                WHERE event_id = :event_id
            """),
            {"event_id": event_id},
        ).one()

    assert tuple(delivery) == ("pending", 1, 0, None, None, None, True)
    assert tuple(history) == (1, False, 503, "HTTPStatusError")
