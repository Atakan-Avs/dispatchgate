from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import ApiKeySettings, Settings

COLLECTION_KEY = "c" * 43
MANAGEMENT_KEY = "m" * 43


def test_database_and_api_keys_share_env_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values = {
        "DISPATCHGATE_DB_HOST": "127.0.0.1",
        "DISPATCHGATE_DB_PORT": "55432",
        "DISPATCHGATE_DB_NAME": "dispatchgate",
        "DISPATCHGATE_DB_USER": "dispatchgate",
        "DISPATCHGATE_DB_PASSWORD": "test_password",
        "DISPATCHGATE_COLLECTION_API_KEY": COLLECTION_KEY,
        "DISPATCHGATE_MANAGEMENT_API_KEY": MANAGEMENT_KEY,
    }

    for name in values:
        monkeypatch.delenv(name, raising=False)

    monkeypatch.chdir(tmp_path)

    (tmp_path / ".env").write_text(
        "\n".join(f"{name}={value}" for name, value in values.items()) + "\n",
        encoding="utf-8",
    )

    database = Settings.model_validate({})
    auth = ApiKeySettings.model_validate({})

    assert database.database_url.database == "dispatchgate"
    assert database.database_url.port == 55432
    assert auth.collection_api_key.get_secret_value() == COLLECTION_KEY
    assert auth.management_api_key.get_secret_value() == MANAGEMENT_KEY


@pytest.mark.parametrize(
    ("collection_key", "management_key"),
    [
        (None, MANAGEMENT_KEY),
        (COLLECTION_KEY, None),
        ("", MANAGEMENT_KEY),
        ("short", MANAGEMENT_KEY),
        (COLLECTION_KEY, "short"),
        ("!" * 43, MANAGEMENT_KEY),
        (COLLECTION_KEY, COLLECTION_KEY),
    ],
)
def test_reject_invalid_api_key_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    collection_key: str | None,
    management_key: str | None,
) -> None:
    monkeypatch.chdir(tmp_path)

    values = {
        "DISPATCHGATE_COLLECTION_API_KEY": collection_key,
        "DISPATCHGATE_MANAGEMENT_API_KEY": management_key,
    }

    for name, value in values.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        ApiKeySettings.model_validate({})
