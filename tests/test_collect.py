import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.parametrize("value", ["NaN", r'"\u0000"', r'"\ud800"'])
def test_collect_rejects_unstorable_payload_over_http(value: str) -> None:
    body = """
    {
        "event_id": "00000000-0000-4000-8000-000000000001",
        "event_type": "purchase",
        "occurred_at": "2026-11-21T12:00:00Z",
        "payload": {"amount_minor": VALUE}
    }
    """.replace("VALUE", value)

    with TestClient(app) as client:
        response = client.post(
            "/v1/collect",
            content=body,
            headers={"Content-Type": "application/json", "X-API-Key": "c" * 43},
        )

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", "payload"]
    assert error["type"] == "value_error"
