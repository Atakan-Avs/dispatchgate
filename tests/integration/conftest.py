from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from app.config import Settings
from app.main import app


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("RELAY_DB_HOST", "127.0.0.1")
    monkeypatch.setenv("RELAY_DB_PORT", "55433")
    monkeypatch.setenv("RELAY_DB_NAME", "relay_test")
    monkeypatch.setenv("RELAY_DB_USER", "relay_test")
    monkeypatch.setenv("RELAY_DB_PASSWORD", "relay_test_password")

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def database(client: TestClient) -> Iterator[Engine]:
    settings = Settings.model_validate({})
    engine = create_engine(settings.database_url)

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(database: Engine) -> Iterator[None]:
    assert database.url.host == "127.0.0.1"
    assert database.url.port == 55433
    assert database.url.database == "relay_test"
    assert database.url.username == "relay_test"

    with database.begin() as connection:
        connection.execute(text("TRUNCATE event_deliveries, events"))

    try:
        yield
    finally:
        with database.begin() as connection:
            connection.execute(text("TRUNCATE event_deliveries, events"))
