from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import ApiKeySettings
from app.main import app


def test_api_key_settings_loaded_at_startup() -> None:
    with TestClient(app):
        settings: ApiKeySettings = app.state.api_key_settings

        assert settings.collection_api_key.get_secret_value() == "c" * 43
        assert settings.management_api_key.get_secret_value() == "m" * 43
        assert app.state.event_engine is None


def test_startup_rejects_missing_api_keys(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DISPATCHGATE_COLLECTION_API_KEY", raising=False)
    monkeypatch.delenv("DISPATCHGATE_MANAGEMENT_API_KEY", raising=False)

    with pytest.raises(ValidationError), TestClient(app):
        pass


@pytest.mark.parametrize(
    ("method", "path", "wrong_key"),
    [
        ("POST", "/v1/collect", "m" * 43),
        ("GET", "/v1/events", "c" * 43),
        (
            "POST",
            "/v1/events/00000000-0000-4000-8000-000000000001/replay",
            "c" * 43,
        ),
    ],
)
@pytest.mark.parametrize(
    ("key_type", "expected_status"),
    [
        ("missing", 401),
        ("empty", 401),
        ("invalid", 401),
        ("non_ascii", 401),
        ("wrong_permission", 403),
    ],
)
def test_reject_unauthorized_requests(
    method: str,
    path: str,
    wrong_key: str,
    key_type: str,
    expected_status: int,
) -> None:
    keys = {
        "empty": b"",
        "invalid": b"x" * 43,
        "non_ascii": bytes([255]) * 43,
        "wrong_permission": wrong_key.encode("ascii"),
    }

    headers = [] if key_type == "missing" else [(b"X-API-Key", keys[key_type])]

    payload = (
        {
            "event_id": "00000000-0000-4000-8000-000000000001",
            "event_type": "purchase",
            "occurred_at": "2026-11-21T12:00:00Z",
            "payload": {"amount_minor": 100},
        }
        if path == "/v1/collect"
        else None
    )

    with TestClient(app) as client:
        response = client.request(
            method,
            path,
            headers=headers,
            json=payload,
        )

        assert response.status_code == expected_status
        assert app.state.event_engine is None

    if expected_status == 401:
        assert response.json() == {"detail": "Invalid or missing API key."}
        assert response.headers["WWW-Authenticate"] == "APIKey"
    else:
        assert response.json() == {"detail": "Insufficient API key permissions."}


def test_openapi_security_configuration() -> None:
    schema = app.openapi()

    assert schema["components"]["securitySchemes"]["DispatchGateApiKey"] == {
        "type": "apiKey",
        "in": "header",
        "name": "X-API-Key",
    }

    operations = [
        ("/v1/collect", "post"),
        ("/v1/events", "get"),
        ("/v1/events/{event_id}/replay", "post"),
    ]

    for path, method in operations:
        operation = schema["paths"][path][method]

        assert operation["security"] == [{"DispatchGateApiKey": []}]
        assert "401" in operation["responses"]
        assert "403" in operation["responses"]

    assert not schema["paths"]["/health"]["get"].get("security")
