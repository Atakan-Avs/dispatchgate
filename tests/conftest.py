import pytest


@pytest.fixture(autouse=True)
def configure_test_api_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DISPATCHGATE_COLLECTION_API_KEY", "c" * 43)
    monkeypatch.setenv("DISPATCHGATE_MANAGEMENT_API_KEY", "m" * 43)
