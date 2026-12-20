import asyncio
from json import loads
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import URL, AsyncClient, MockTransport, Request, Response
from sqlalchemy import Engine, text

from app.async_queries import claim_webhook_delivery, mark_webhook_delivered
from app.database import create_database_engine
from app.webhook_worker import deliver_one


def test_worker_delivers_webhook(client: TestClient, database: Engine) -> None:
    event_id = str(uuid4())
    event: dict[str, object] = {
        "event_id": event_id,
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {"amount_minor": 12990, "currency": "TRY"},
    }

    assert (
        client.post(
            "/v1/collect", json=event, headers={"X-API-Key": "c" * 43}
        ).status_code
        == 204
    )

    def handler(request: Request) -> Response:
        assert request.method == "POST"
        assert request.headers["Idempotency-Key"] == event_id
        assert loads(request.content) == event

        return Response(200)

    async def run() -> int | None:
        engine = create_database_engine()

        try:
            async with AsyncClient(transport=MockTransport(handler)) as http_client:
                return await deliver_one(
                    engine, http_client, URL("https://example.test/webhook")
                )
        finally:
            await engine.dispose()

    assert asyncio.run(run()) == 0

    with database.connect() as connection:
        delivery = connection.execute(
            text("""
                SELECT status, attempt_count, next_attempt_at
                FROM event_deliveries
                WHERE event_id = :event_id
            """),
            {"event_id": event_id},
        ).one()

    assert delivery.status == "delivered"
    assert delivery.attempt_count == 1
    assert delivery.next_attempt_at is None


@pytest.mark.parametrize(
    ("status_code", "retry_after", "expected_status", "expected_delay"),
    [
        (400, None, "failed", None),
        (401, None, "failed", None),
        (408, None, "pending", 10),
        (429, None, "pending", 10),
        (503, None, "pending", 10),
        (429, "60", "pending", 60),
        (503, "120", "pending", 120),
        (429, "2", "pending", 10),
        (429, "invalid", "pending", 10),
        (400, "60", "failed", None),
    ],
)
def test_worker_retries_failed_webhook(
    client: TestClient,
    database: Engine,
    status_code: int,
    retry_after: str | None,
    expected_status: str,
    expected_delay: int | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def maximum_jitter(_minimum: int, maximum: int) -> int:
        return maximum

    monkeypatch.setattr("app.webhook_worker.randint", maximum_jitter)

    event_id = str(uuid4())
    event = {
        "event_id": event_id,
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {"amount_minor": 12990, "currency": "TRY"},
    }

    assert (
        client.post(
            "/v1/collect", json=event, headers={"X-API-Key": "c" * 43}
        ).status_code
        == 204
    )

    def handler(request: Request) -> Response:
        headers = {"Retry-After": retry_after} if retry_after is not None else {}
        return Response(status_code, headers=headers)

    async def run() -> int | None:
        engine = create_database_engine()

        try:
            async with AsyncClient(transport=MockTransport(handler)) as http_client:
                return await deliver_one(
                    engine, http_client, URL("https://example.test/webhook")
                )
        finally:
            await engine.dispose()

    assert asyncio.run(run()) == 1

    with database.connect() as connection:
        delivery = connection.execute(
            text("""
                SELECT
                    status,
                    attempt_count,
                    next_attempt_at,
                    last_error,
                    last_http_status,
                    failed_at,
                    EXTRACT(EPOCH FROM next_attempt_at - CURRENT_TIMESTAMP)
                        AS retry_delay
                FROM event_deliveries
                WHERE event_id = :event_id
            """),
            {"event_id": event_id},
        ).one()

    assert delivery.status == expected_status
    assert delivery.attempt_count == 1
    assert (delivery.next_attempt_at is not None) == (expected_status == "pending")
    assert delivery.last_error == "HTTPStatusError"
    assert delivery.last_http_status == status_code
    assert (delivery.failed_at is not None) == (expected_status == "failed")

    if expected_delay is not None:
        assert expected_delay - 5 < delivery.retry_delay <= expected_delay
    else:
        assert delivery.retry_delay is None


def test_worker_delivers_after_retry(client: TestClient, database: Engine) -> None:
    event_id = str(uuid4())
    event = {
        "event_id": event_id,
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {"amount_minor": 12990, "currency": "TRY"},
    }

    assert (
        client.post(
            "/v1/collect", json=event, headers={"X-API-Key": "c" * 43}
        ).status_code
        == 204
    )

    attempts = 0

    def handler(request: Request) -> Response:
        nonlocal attempts
        attempts += 1

        assert request.headers["Idempotency-Key"] == event_id

        return Response(503 if attempts == 1 else 200)

    async def run() -> int | None:
        engine = create_database_engine()

        try:
            async with AsyncClient(transport=MockTransport(handler)) as http_client:
                return await deliver_one(
                    engine, http_client, URL("https://example.test/webhook")
                )
        finally:
            await engine.dispose()

    assert asyncio.run(run()) == 1
    assert asyncio.run(run()) is None

    with database.begin() as connection:
        connection.execute(
            text("""
                UPDATE event_deliveries
                SET next_attempt_at = CURRENT_TIMESTAMP
                WHERE event_id = :event_id
            """),
            {"event_id": event_id},
        )

    assert asyncio.run(run()) == 0
    assert attempts == 2

    with database.connect() as connection:
        delivery = connection.execute(
            text("""
                SELECT status, attempt_count, next_attempt_at,
                    last_error, last_http_status, failed_at
                FROM event_deliveries
                WHERE event_id = :event_id
            """),
            {"event_id": event_id},
        ).one()

    assert delivery.status == "delivered"
    assert delivery.attempt_count == 2
    assert delivery.next_attempt_at is None
    assert delivery.last_error is None
    assert delivery.last_http_status is None
    assert delivery.failed_at is None

    with database.connect() as connection:
        history = connection.execute(
            text("""
                SELECT
                    replay_generation,
                    attempt_count,
                    is_successful,
                    http_status,
                    error_type
                FROM event_delivery_attempts
                WHERE event_id = :event_id
                ORDER BY replay_generation, attempt_count
            """),
            {"event_id": event_id},
        ).all()

    assert [tuple(attempt) for attempt in history] == [
        (0, 1, False, 503, "HTTPStatusError"),
        (0, 2, True, 200, None),
    ]


def test_worker_stops_after_max_attempts(client: TestClient, database: Engine) -> None:
    event_id = str(uuid4())
    event = {
        "event_id": event_id,
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {"amount_minor": 12990, "currency": "TRY"},
    }

    assert (
        client.post(
            "/v1/collect", json=event, headers={"X-API-Key": "c" * 43}
        ).status_code
        == 204
    )

    attempts = 0

    def handler(request: Request) -> Response:
        nonlocal attempts
        attempts += 1
        return Response(503)

    async def run() -> int | None:
        engine = create_database_engine()

        try:
            async with AsyncClient(transport=MockTransport(handler)) as http_client:
                return await deliver_one(
                    engine, http_client, URL("https://example.test/webhook")
                )
        finally:
            await engine.dispose()

    for attempt in range(3):
        if attempt > 0:
            with database.begin() as connection:
                connection.execute(
                    text("""
                        UPDATE event_deliveries
                        SET next_attempt_at = CURRENT_TIMESTAMP
                        WHERE event_id = :event_id
                    """),
                    {"event_id": event_id},
                )

        assert asyncio.run(run()) == 1

    assert asyncio.run(run()) is None
    assert attempts == 3

    with database.connect() as connection:
        delivery = connection.execute(
            text("""
                SELECT status, attempt_count, next_attempt_at,
                    last_error, last_http_status, failed_at
                FROM event_deliveries
                WHERE event_id = :event_id
            """),
            {"event_id": event_id},
        ).one()

    assert delivery.status == "failed"
    assert delivery.attempt_count == 3
    assert delivery.next_attempt_at is None
    assert delivery.last_error == "HTTPStatusError"
    assert delivery.last_http_status == 503
    assert delivery.failed_at is not None

    response = client.get(
        "/v1/events",
        params={"delivery_status": "failed"},
        headers={"X-API-Key": "m" * 43},
    )

    assert response.status_code == 200

    saved_event = next(item for item in response.json() if item["event_id"] == event_id)

    assert saved_event["delivery_status"] == "failed"
    assert saved_event["last_error"] == "HTTPStatusError"
    assert saved_event["last_http_status"] == 503
    assert saved_event["failed_at"] is not None


def test_workers_do_not_claim_same_delivery(client: TestClient) -> None:
    event_id = str(uuid4())
    event: dict[str, object] = {
        "event_id": event_id,
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {},
    }

    assert (
        client.post(
            "/v1/collect", json=event, headers={"X-API-Key": "c" * 43}
        ).status_code
        == 204
    )

    attempts = 0

    def handler(request: Request) -> Response:
        nonlocal attempts
        attempts += 1
        return Response(200)

    async def run() -> None:
        engine = create_database_engine()
        url = URL("https://example.test/webhook")

        try:
            async with AsyncClient(transport=MockTransport(handler)) as http_client:
                results = await asyncio.gather(
                    deliver_one(engine, http_client, url),
                    deliver_one(engine, http_client, url),
                )

            assert results.count(0) == 1
            assert results.count(None) == 1
        finally:
            await engine.dispose()

    asyncio.run(run())

    assert attempts == 1


def test_worker_recovers_expired_claim(client: TestClient, database: Engine) -> None:
    event_id = uuid4()
    event: dict[str, object] = {
        "event_id": str(event_id),
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {},
    }

    assert (
        client.post(
            "/v1/collect", json=event, headers={"X-API-Key": "c" * 43}
        ).status_code
        == 204
    )

    async def run() -> None:
        engine = create_database_engine()

        try:
            async with engine.begin() as connection:
                result = await claim_webhook_delivery(connection, max_attempts=3)
                first_claim = next(result.all())

            assert first_claim.attempt_count == 1

            with database.begin() as connection:
                connection.execute(
                    text("""
                        UPDATE event_deliveries
                        SET next_attempt_at = CURRENT_TIMESTAMP
                        WHERE event_id = :event_id
                    """),
                    {"event_id": event_id},
                )

            async with engine.begin() as connection:
                result = await claim_webhook_delivery(connection, max_attempts=3)
                second_claim = next(result.all())

            assert second_claim.event_id == event_id
            assert second_claim.attempt_count == 2

            async with engine.begin() as connection:
                result = await mark_webhook_delivered(
                    connection,
                    event_id=event_id,
                    attempt_count=1,
                    replay_generation=0,
                )
                assert next(result.all(), None) is None

                result = await mark_webhook_delivered(
                    connection,
                    event_id=event_id,
                    attempt_count=2,
                    replay_generation=0,
                )
                assert next(result.all(), None) is not None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_worker_fails_expired_final_claim(client: TestClient, database: Engine) -> None:
    event_id = str(uuid4())
    event: dict[str, object] = {
        "event_id": event_id,
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {},
    }

    assert (
        client.post(
            "/v1/collect", json=event, headers={"X-API-Key": "c" * 43}
        ).status_code
        == 204
    )

    with database.begin() as connection:
        connection.execute(
            text("""
                UPDATE event_deliveries
                SET attempt_count = 3,
                    next_attempt_at = CURRENT_TIMESTAMP,
                    last_error = 'HTTPStatusError',
                    last_http_status = 503
                WHERE event_id = :event_id
            """),
            {"event_id": event_id},
        )

    def handler(request: Request) -> Response:
        raise AssertionError("Exhausted delivery must not be sent again")

    async def run() -> int | None:
        engine = create_database_engine()

        try:
            async with AsyncClient(transport=MockTransport(handler)) as http_client:
                return await deliver_one(
                    engine, http_client, URL("https://example.test/webhook")
                )
        finally:
            await engine.dispose()

    assert asyncio.run(run()) == 1

    with database.connect() as connection:
        delivery = connection.execute(
            text("""
                SELECT status, attempt_count, next_attempt_at,
                    last_error, last_http_status, failed_at
                FROM event_deliveries
                WHERE event_id = :event_id
            """),
            {"event_id": event_id},
        ).one()

    assert delivery.status == "failed"
    assert delivery.attempt_count == 3
    assert delivery.next_attempt_at is None
    assert delivery.last_error == "AttemptsExhausted"
    assert delivery.last_http_status is None
    assert delivery.failed_at is not None
