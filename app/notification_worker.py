import asyncio
from argparse import ArgumentParser
from random import randint
from sys import stderr

from httpx2 import URL, AsyncClient, HTTPError, HTTPStatusError, InvalidURL
from sqlalchemy.ext.asyncio import AsyncEngine

from app.async_queries import (
    claim_alert_notification,
    mark_alert_notification_delivered,
    record_alert_notification_failure,
)
from app.database import create_database_engine
from app.webhook_worker import parse_retry_after

MAX_ATTEMPTS = 3
INITIAL_RETRY_SECONDS = 5


async def deliver_one(engine: AsyncEngine, client: AsyncClient, url: URL) -> int | None:
    async with engine.begin() as connection:
        result = await claim_alert_notification(connection, max_attempts=MAX_ATTEMPTS)
        notification = next(result.all(), None)

    if notification is None:
        return None

    if notification.status == "failed":
        print("Notification attempts exhausted.", file=stderr)
        return 1

    notification_id = notification.notification_id
    attempt_count = notification.attempt_count

    if (
        notification_id is None
        or notification.alert_id is None
        or notification.source_id is None
        or attempt_count is None
        or notification.created_at is None
        or notification.started_at is None
        or notification.notification_type not in {"opened", "resolved"}
    ):
        raise RuntimeError("Invalid alert notification.")

    resolved_at = notification.resolved_at

    if notification.notification_type == "resolved" and resolved_at is None:
        raise RuntimeError("Missing alert resolution time.")

    payload = {
        "notification_id": str(notification_id),
        "alert_id": str(notification.alert_id),
        "source_id": str(notification.source_id),
        "notification_type": notification.notification_type,
        "created_at": notification.created_at.isoformat(),
        "started_at": notification.started_at.isoformat(),
        "resolved_at": (
            resolved_at.isoformat()
            if notification.notification_type == "resolved" and resolved_at is not None
            else None
        ),
    }

    try:
        async with (
            asyncio.timeout(10),
            client.stream(
                "POST",
                url,
                json=payload,
                headers={"Idempotency-Key": str(notification_id)},
            ) as response,
        ):
            response.raise_for_status()
    except (HTTPError, TimeoutError) as error:
        retryable = True
        http_status = None

        if isinstance(error, HTTPStatusError):
            http_status = error.response.status_code
            retryable = http_status in {408, 429} or 500 <= http_status < 600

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
            result = await record_alert_notification_failure(
                connection,
                notification_id=notification_id,
                attempt_count=attempt_count,
                retry_seconds=retry_seconds,
                last_error=type(error).__name__,
                last_http_status=http_status,
            )
            failure = next(result.all(), None)

        status = failure.status if failure is not None else "claim changed"
        print(
            f"Notification {notification_id} failed: "
            f"{type(error).__name__} ({status}).",
            file=stderr,
        )
        return 1

    async with engine.begin() as connection:
        result = await mark_alert_notification_delivered(
            connection,
            notification_id=notification_id,
            attempt_count=attempt_count,
        )
        updated = next(result.all(), None) is not None

    if not updated:
        print("Notification claimed again.", file=stderr)
        return 1

    print(f"Delivered alert notification {notification_id}.")
    return 0


async def run_worker(url: URL, *, watch: bool) -> int:
    engine = create_database_engine()

    try:
        async with AsyncClient(trust_env=False) as client:
            while True:
                result = await deliver_one(engine, client, url)

                if not watch:
                    if result is None:
                        print("No alert notification is due.")
                        return 0
                    return result

                if result is None:
                    await asyncio.sleep(1)
    finally:
        await engine.dispose()


def main() -> None:
    parser = ArgumentParser(description="Send queued DispatchGate alert notifications.")
    parser.add_argument("webhook_url")
    parser.add_argument(
        "--watch", action="store_true", help="Keep polling for notifications."
    )
    args = parser.parse_args()

    try:
        url = URL(args.webhook_url)
    except InvalidURL:
        parser.error("Invalid webhook URL.")

    if url.scheme not in {"http", "https"} or not url.host:
        parser.error("Invalid webhook URL.")

    try:
        exit_code = asyncio.run(run_worker(url, watch=args.watch))
    except KeyboardInterrupt:
        raise SystemExit(130) from None

    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
