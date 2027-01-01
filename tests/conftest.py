import pytest


@pytest.fixture(autouse=True)
def configure_test_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DISPATCHGATE_COLLECTION_API_KEY", "c" * 43)
    monkeypatch.setenv("DISPATCHGATE_MANAGEMENT_API_KEY", "m" * 43)
    # Nothing listens here, so unit tests never reach a real Redis.
    monkeypatch.setenv("DISPATCHGATE_REDIS_PORT", "1")
