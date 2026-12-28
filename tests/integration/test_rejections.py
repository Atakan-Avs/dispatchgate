from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from app.config import RateLimitSettings
from app.main import app
from app.utils.rejections import save_rejections

MANAGEMENT_HEADERS = {"X-API-Key": "m" * 43}


def test_rate_limited_requests_are_reported_as_traffic(client: TestClient) -> None:
    app.state.rate_limit_settings = RateLimitSettings(rate_limit_requests=2)
    source_id = client.post(
        "/v1/sources", json={"name": "busy-source"}, headers=MANAGEMENT_HEADERS
    ).json()["source_id"]
    api_key = client.post(
        f"/v1/sources/{source_id}/api-key", headers=MANAGEMENT_HEADERS
    ).json()["api_key"]
    start_at = datetime.now(UTC).replace(second=0, microsecond=0)

    def collect() -> int:
        event: dict[str, object] = {
            "event_id": str(uuid4()),
            "event_type": "purchase",
            "occurred_at": "2026-12-12T12:00:00Z",
            "payload": {},
        }
        return client.post(
            "/v1/collect", json=event, headers={"X-API-Key": api_key}
        ).status_code

    assert client.portal is not None
    assert [collect() for _ in range(4)] == [204, 204, 429, 429]
    client.portal.call(save_rejections, app)
    assert collect() == 429
    client.portal.call(save_rejections, app)
    assert not app.state.rejections

    # Two minutes, in case the test crosses a minute boundary.
    params = {
        "start_at": start_at.isoformat(),
        "end_at": (start_at + timedelta(minutes=2)).isoformat(),
    }
    for path in ("traffic", "timeline"):
        rows = client.get(
            f"/v1/sources/{source_id}/{path}",
            headers=MANAGEMENT_HEADERS,
            params=params,
        ).json()

        assert sum(row["event_count"] for row in rows) == 2
        assert sum(row["rejected_count"] for row in rows) == 3
