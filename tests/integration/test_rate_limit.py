from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.config import RateLimitSettings
from app.main import app
from app.utils.rate_limit import create_redis
from app.utils.rejections import save_rejections


def collect(client: TestClient, api_key: str = "c" * 43) -> Response:
    event: dict[str, object] = {
        "event_id": str(uuid4()),
        "event_type": "purchase",
        "occurred_at": "2026-12-12T12:00:00Z",
        "payload": {},
    }
    return client.post("/v1/collect", json=event, headers={"X-API-Key": api_key})


def create_source_key(client: TestClient, name: str) -> str:
    headers = {"X-API-Key": "m" * 43}
    source = client.post("/v1/sources", json={"name": name}, headers=headers).json()
    return client.post(
        f"/v1/sources/{source['source_id']}/api-key", headers=headers
    ).json()["api_key"]


def test_concurrent_requests_do_not_exceed_the_limit(client: TestClient) -> None:
    app.state.rate_limit_settings = RateLimitSettings(rate_limit_requests=10)

    with ThreadPoolExecutor(max_workers=20) as executor:
        futures = [executor.submit(collect, client) for _ in range(40)]
        statuses = Counter(future.result().status_code for future in futures)

    assert statuses == {204: 10, 429: 30}


def test_sources_have_separate_limits(client: TestClient) -> None:
    app.state.rate_limit_settings = RateLimitSettings(rate_limit_requests=1)
    first = create_source_key(client, "first-source")
    second = create_source_key(client, "second-source")

    assert collect(client, first).status_code == 204
    assert collect(client, first).status_code == 429
    assert collect(client, second).status_code == 204

    # Save the rejection before the test database is cleaned.
    assert client.portal is not None
    client.portal.call(save_rejections, app)


def test_rejected_requests_do_not_extend_the_window(client: TestClient) -> None:
    app.state.rate_limit_settings = RateLimitSettings(
        rate_limit_requests=1, rate_limit_window_seconds=1
    )

    assert collect(client).status_code == 204
    sleep(0.6)
    rejected = collect(client)
    assert rejected.status_code == 429
    assert rejected.headers["Retry-After"] == "1"
    sleep(0.6)
    assert collect(client).status_code == 204


def test_events_are_accepted_without_redis(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    settings = RateLimitSettings(rate_limit_requests=1, redis_port=1)
    app.state.rate_limit_settings = settings
    app.state.redis = create_redis(settings)

    assert [collect(client).status_code for _ in range(3)] == [204, 204, 204]
    assert "Rate limit skipped: ConnectionError" in caplog.text
