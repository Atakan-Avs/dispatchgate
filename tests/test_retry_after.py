from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import pytest

from app.webhook_worker import MAX_RETRY_AFTER_SECONDS, parse_retry_after


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("", None),
        ("0", 0),
        ("60", 60),
        (" 120 ", 120),
        ("-10", None),
        ("1.5", None),
        ("invalid", None),
        ("86400", 86400),
        ("86401", MAX_RETRY_AFTER_SECONDS),
        ("2147483648", MAX_RETRY_AFTER_SECONDS),
    ],
)
def test_parse_retry_after(
    value: str | None,
    expected: int | None,
) -> None:
    assert parse_retry_after(value) == expected


def test_parse_retry_after_future_date() -> None:
    retry_at = datetime.now(UTC) + timedelta(seconds=60)
    value = format_datetime(retry_at, usegmt=True)

    seconds = parse_retry_after(value)

    assert seconds is not None
    assert 55 <= seconds <= 60


def test_parse_retry_after_past_date() -> None:
    retry_at = datetime.now(UTC) - timedelta(seconds=60)
    value = format_datetime(retry_at, usegmt=True)

    assert parse_retry_after(value) is None
