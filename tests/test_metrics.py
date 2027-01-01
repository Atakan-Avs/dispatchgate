import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.parametrize(
    ("headers", "status_code"),
    [({}, 401), ({"X-API-Key": "x" * 43}, 401), ({"X-API-Key": "c" * 43}, 403)],
)
def test_metrics_require_management_key(
    headers: dict[str, str], status_code: int
) -> None:
    with TestClient(app) as client:
        response = client.get("/metrics", headers=headers)

    assert response.status_code == status_code
