import pytest
from fastapi.testclient import TestClient

from app.main import app

DESTINATION = {"name": "accounting", "url": "https://accounting.test/events"}


@pytest.mark.parametrize(
    "change",
    [
        {"name": "Accounting"},
        {"url": "ftp://accounting.test"},
        {"url": "accounting.test"},
        {"extra": True},
    ],
)
def test_create_destination_rejects_invalid_input(change: dict[str, object]) -> None:
    with TestClient(app, headers={"X-API-Key": "m" * 43}) as client:
        response = client.post("/v1/destinations", json=DESTINATION | change)

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("headers", "status_code"),
    [({}, 401), ({"X-API-Key": "x" * 43}, 401), ({"X-API-Key": "c" * 43}, 403)],
)
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/v1/destinations"),
        ("GET", "/v1/destinations"),
        ("PATCH", "/v1/destinations/accounting"),
    ],
)
def test_destinations_require_management_key(
    method: str, path: str, headers: dict[str, str], status_code: int
) -> None:
    body = {"POST": DESTINATION, "GET": None, "PATCH": {"is_active": False}}[method]

    with TestClient(app) as client:
        response = client.request(method, path, headers=headers, json=body)

    assert response.status_code == status_code
