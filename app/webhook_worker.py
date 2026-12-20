import asyncio
from argparse import ArgumentParser
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import ceil
from random import randint
from sys import stderr
from time import monotonic_ns

from httpx2 import URL, AsyncClient, HTTPError, HTTPStatusError, InvalidURL
from sqlalchemy.ext.asyncio import AsyncEngine

from app.async_queries import (
    claim_webhook_delivery,
    insert_delivery_attempt,
    mark_webhook_delivered,
    record_webhook_failure,
)
from app.database import create_database_engine
from app.err import (
    INVALID_WEBHOOK_URL,
    MISSING_DELIVERY_ATTEMPT_COUNT,
    MISSING_DELIVERY_REPLAY_GENERATION,
    WEBHOOK_ATTEMPT_FAILED,
    WEBHOOK_ATTEMPTS_EXHAUSTED,
    WEBHOOK_DELIVERY_CLAIMED_AGAIN,
)
from app.schemas import EventCreate

MAX_ATTEMPTS = 3
INITIAL_RETRY_SECONDS = 5
MAX_RETRY_AFTER_SECONDS = 2_147_483_647


def parse_retry_after(value: str | None) -> int | None:
    if value is None:
        return None

    value = value.strip()

    try:
        if value.isascii() and value.isdecimal():
            seconds = int(value)
        else:
            retry_at = parsedate_to_datetime(value)

            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=UTC)

            seconds = ceil((retry_at - datetime.now(UTC)).total_seconds())
    except ValueError, OverflowError:
        return None

    if not 0 <= seconds <= MAX_RETRY_AFTER_SECONDS:
        return None

    return seconds


async def deliver_one(engine: AsyncEngine, client: AsyncClient, url: URL) -> int | None:
    async with engine.begin() as connection:
        result = await claim_webhook_delivery(connection, max_attempts=MAX_ATTEMPTS)
        delivery = next(result.all(), None)

    if delivery is None:
        return None

    if delivery.status == "failed":
        print(WEBHOOK_ATTEMPTS_EXHAUSTED, file=stderr)
        return 1

    attempt_count = delivery.attempt_count
    if attempt_count is None:
        raise RuntimeError(MISSING_DELIVERY_ATTEMPT_COUNT)

    replay_generation = delivery.replay_generation
    if replay_generation is None:
        raise RuntimeError(MISSING_DELIVERY_REPLAY_GENERATION)

    event = EventCreate.model_validate(
        {
            "event_id": delivery.event_id,
            "event_type": delivery.event_type,
            "occurred_at": delivery.occurred_at,
            "payload": delivery.payload,
        }
    )

    started_at = datetime.now(UTC)
    started_ns = monotonic_ns()
    http_status: int | None = None

    try:
        async with (
            asyncio.timeout(10),
            client.stream(
                "POST",
                url,
                json=event.model_dump(mode="json"),
                headers={"Idempotency-Key": str(event.event_id)},
            ) as response,
        ):
            http_status = response.status_code
            response.raise_for_status()
    except (HTTPError, TimeoutError) as error:
        duration_ms = (monotonic_ns() - started_ns) // 1_000_000
        retryable = True

        if isinstance(error, HTTPStatusError):
            status_code = error.response.status_code
            retryable = status_code in {408, 429} or 500 <= status_code < 600

        retry_seconds = (
            INITIAL_RETRY_SECONDS * 2 ** (attempt_count - 1)
            if retryable and attempt_count < MAX_ATTEMPTS
            else None
        )

        if retry_seconds is not None:
            retry_seconds += randint(0, retry_seconds)

            if isinstance(error, HTTPStatusError):
                retry_after = parse_retry_after(
                    error.response.headers.get("Retry-After")
                )

                if retry_after is not None:
                    retry_seconds = max(retry_seconds, retry_after)

        async with engine.begin() as connection:
            result = await record_webhook_failure(
                connection,
                event_id=event.event_id,
                attempt_count=attempt_count,
                replay_generation=replay_generation,
                retry_seconds=retry_seconds,
                last_error=type(error).__name__,
                last_http_status=(
                    error.response.status_code
                    if isinstance(error, HTTPStatusError)
                    else None
                ),
            )
            failure = next(result.all(), None)

            if failure is not None:
                await insert_delivery_attempt(
                    connection,
                    event_id=event.event_id,
                    replay_generation=replay_generation,
                    attempt_count=attempt_count,
                    started_at=started_at,
                    duration_ms=duration_ms,
                    is_successful=False,
                    http_status=http_status,
                    error_type=type(error).__name__,
                )
        status = failure.status if failure is not None else "claim changed"
        print(
            WEBHOOK_ATTEMPT_FAILED.format(
                error_type=type(error).__name__,
                status=status,
            ),
            file=stderr,
        )
        return 1

    duration_ms = (monotonic_ns() - started_ns) // 1_000_000

    async with engine.begin() as connection:
        result = await mark_webhook_delivered(
            connection,
            event_id=event.event_id,
            attempt_count=attempt_count,
            replay_generation=replay_generation,
        )
        updated = next(result.all(), None) is not None

        if updated:
            await insert_delivery_attempt(
                connection,
                event_id=event.event_id,
                replay_generation=replay_generation,
                attempt_count=attempt_count,
                started_at=started_at,
                duration_ms=duration_ms,
                is_successful=True,
                http_status=http_status,
                error_type=None,
            )

    if not updated:
        print(WEBHOOK_DELIVERY_CLAIMED_AGAIN, file=stderr)
        return 1

    print(f"Delivered webhook event {event.event_id}.")
    return 0


async def run_worker(url: URL, *, watch: bool) -> int:
    engine = create_database_engine()
    try:
        async with AsyncClient(trust_env=False) as client:
            while True:
                result = await deliver_one(engine, client, url)
                if not watch:
                    if result is None:
                        print("No webhook delivery is due.")
                        return 0
                    return result
                if result is None:
                    await asyncio.sleep(1)
    finally:
        await engine.dispose()


def main() -> None:
    parser = ArgumentParser(description="Send queued DispatchGate webhook deliveries.")
    parser.add_argument("webhook_url")
    parser.add_argument(
        "--watch", action="store_true", help="Keep polling for deliveries."
    )
    args = parser.parse_args()

    try:
        url = URL(args.webhook_url)
    except InvalidURL:
        parser.error(INVALID_WEBHOOK_URL)
    if url.scheme not in {"http", "https"} or not url.host:
        parser.error(INVALID_WEBHOOK_URL)

    try:
        exit_code = asyncio.run(run_worker(url, watch=args.watch))
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
