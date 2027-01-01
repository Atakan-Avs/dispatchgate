from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.parametrize(
    ("parameter", "value"),
    [("limit", 0), ("limit", 101), ("offset", -1), ("offset", 2147483648)],
)
def test_list_delivery_attempts_rejects_invalid_page(
    parameter: str, value: int
) -> None:
    with TestClient(app, headers={"X-API-Key": "m" * 43}) as client:
        response = client.get(
            f"/v1/events/{uuid4()}/attempts", params={parameter: value}
        )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", parameter]


@pytest.mark.parametrize(
    ("headers", "status_code"),
    [({}, 401), ({"X-API-Key": "x" * 43}, 401), ({"X-API-Key": "c" * 43}, 403)],
)
def test_list_delivery_attempts_requires_management_key(
    headers: dict[str, str], status_code: int
) -> None:
    with TestClient(app) as client:
        response = client.get(f"/v1/events/{uuid4()}/attempts", headers=headers)

    assert response.status_code == status_code
