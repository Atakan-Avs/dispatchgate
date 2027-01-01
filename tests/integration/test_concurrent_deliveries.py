import asyncio
from functools import partial
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import URL, AsyncClient, MockTransport, Request, Response
from sqlalchemy import Engine, text

from app.utils import delivery
from app.webhook_worker import deliver_one


def test_concurrent_deliveries_send_each_event_once(
    client: TestClient, database: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    event_ids = {str(uuid4()) for _ in range(20)}

    for event_id in event_ids:
        response = client.post(
            "/v1/collect",
            headers={"X-API-Key": "c" * 43},
            json={
                "event_id": event_id,
                "event_type": "purchase",
                "occurred_at": "2026-12-20T10:00:00Z",
                "payload": {},
            },
        )
        assert response.status_code == 204

    received: list[str] = []
    active = 0
    most_active = 0

    async def handler(request: Request) -> Response:
        nonlocal active, most_active
        received.append(request.headers["Idempotency-Key"])
        active += 1
        most_active = max(most_active, active)
        await asyncio.sleep(0.02)
        active -= 1
        return Response(200)

    monkeypatch.setattr(
        delivery,
        "AsyncClient",
        partial(AsyncClient, transport=MockTransport(handler)),
    )

    def count_pending() -> int:
        with database.connect() as connection:
            return connection.execute(
                text("SELECT count(*) FROM event_deliveries WHERE status = 'pending'")
            ).scalar_one()

    async def run() -> None:
        worker = asyncio.create_task(
            delivery.run_worker(
                deliver_one,
                URL("https://example.test/webhook"),
                watch=True,
                idle_message="",
                concurrency=5,
            )
        )

        try:
            async with asyncio.timeout(10):
                while count_pending():
                    await asyncio.sleep(0.01)
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    asyncio.run(run())

    with database.connect() as connection:
        attempts = connection.execute(
            text("""
                SELECT count(*), count(*) FILTER (WHERE is_successful)
                FROM event_delivery_attempts
            """)
        ).one()

    assert sorted(received) == sorted(event_ids)
    assert tuple(attempts) == (20, 20)
    assert 1 < most_active <= 5
