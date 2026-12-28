import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from httpx2 import URL
from sqlalchemy.exc import OperationalError

from app.utils import delivery


class StopLoop(Exception):
    pass


def make_connection_error() -> OperationalError:
    return OperationalError("select 1", {}, Exception("connection lost"))


def run(deliver_one: AsyncMock, *, watch: bool) -> int:
    return asyncio.run(
        delivery.run_worker(
            deliver_one,
            URL("https://example.test/webhook"),
            watch=watch,
            idle_message="Nothing is due.",
        )
    )


@pytest.fixture(autouse=True)
def sleep(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    engine = Mock(dispose=AsyncMock())
    sleep = AsyncMock()
    monkeypatch.setattr(delivery, "create_database_engine", lambda: engine)
    monkeypatch.setattr(delivery.asyncio, "sleep", sleep)
    return sleep


def test_watch_survives_connection_error(sleep: AsyncMock) -> None:
    deliver_one = AsyncMock(side_effect=[make_connection_error(), 0, StopLoop])

    with pytest.raises(StopLoop):
        run(deliver_one, watch=True)

    assert deliver_one.await_count == 3
    sleep.assert_awaited_once_with(delivery.RECONNECT_SECONDS)


def test_single_run_reports_connection_error() -> None:
    with pytest.raises(OperationalError):
        run(AsyncMock(side_effect=make_connection_error()), watch=False)


@pytest.mark.parametrize(("result", "exit_code"), [(None, 0), (0, 0), (1, 1)])
def test_single_run_exit_code(result: int | None, exit_code: int) -> None:
    assert run(AsyncMock(return_value=result), watch=False) == exit_code
