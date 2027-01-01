from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import Engine, create_engine, text

from app.config import Settings
from app.main import app


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("DISPATCHGATE_DB_HOST", "127.0.0.1")
    monkeypatch.setenv("DISPATCHGATE_DB_PORT", "55433")
    monkeypatch.setenv("DISPATCHGATE_DB_NAME", "dispatchgate_test")
    monkeypatch.setenv("DISPATCHGATE_DB_USER", "dispatchgate_test")
    monkeypatch.setenv("DISPATCHGATE_DB_PASSWORD", "dispatchgate_test_password")
    monkeypatch.setenv("DISPATCHGATE_REDIS_HOST", "127.0.0.1")
    monkeypatch.setenv("DISPATCHGATE_REDIS_PORT", "56379")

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
def clean_redis() -> None:
    with Redis(host="127.0.0.1", port=56379) as redis:
        redis.flushdb()  # pyright: ignore[reportUnknownMemberType]


@pytest.fixture(autouse=True)
def clean_database(database: Engine) -> Iterator[None]:
    assert database.url.host == "127.0.0.1"
    assert database.url.port == 55433
    assert database.url.database == "dispatchgate_test"
    assert database.url.username == "dispatchgate_test"

    with database.begin() as connection:
        connection.execute(text("TRUNCATE event_sources, webhook_destinations CASCADE"))
        connection.execute(
            text("""
                INSERT INTO webhook_destinations (name, url)
                VALUES ('webhook', 'https://example.test/webhook')
            """)
        )

    try:
        yield
    finally:
        with database.begin() as connection:
            connection.execute(
                text("TRUNCATE event_sources, webhook_destinations CASCADE")
            )
