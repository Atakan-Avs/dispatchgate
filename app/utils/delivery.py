"""Shared command and polling loop of the webhook delivery workers."""

import asyncio
from argparse import ArgumentParser
from collections.abc import Awaitable, Callable
from sys import stderr

from httpx2 import URL, AsyncClient, InvalidURL
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import WebhookSettings
from app.database import CONNECTION_ERRORS, POOL_SIZE, create_database_engine
from app.err import INVALID_WEBHOOK_URL
from app.utils.signature import WebhookSignature

IDLE_SECONDS = 1
RECONNECT_SECONDS = 5

type DeliverOne = Callable[[AsyncEngine, AsyncClient, URL], Awaitable[int | None]]


async def _watch(
    deliver_one: DeliverOne, engine: AsyncEngine, client: AsyncClient, url: URL
) -> None:
    while True:
        try:
            result = await deliver_one(engine, client, url)
        except CONNECTION_ERRORS as error:
            print(f"Database unavailable: {type(error).__name__}", file=stderr)
            await asyncio.sleep(RECONNECT_SECONDS)
            continue

        if result is None:
            await asyncio.sleep(IDLE_SECONDS)


async def run_worker(
    deliver_one: DeliverOne,
    url: URL,
    *,
    watch: bool,
    idle_message: str,
    concurrency: int = 1,
) -> int:
    secret = WebhookSettings.model_validate({}).webhook_signing_secret
    auth = WebhookSignature(secret) if secret is not None else None
    engine = create_database_engine()

    try:
        async with AsyncClient(trust_env=False, auth=auth) as client:
            if not watch:
                result = await deliver_one(engine, client, url)
                if result is None:
                    print(idle_message)
                    return 0
                return result

            # Each loop claims its own delivery, so a slow one only blocks itself.
            async with asyncio.TaskGroup() as group:
                for _ in range(concurrency):
                    group.create_task(_watch(deliver_one, engine, client, url))
            return 0
    finally:
        await engine.dispose()


def run_command(
    deliver_one: DeliverOne, *, description: str, idle_message: str
) -> None:
    parser = ArgumentParser(description=description)
    parser.add_argument("webhook_url")
    parser.add_argument("--watch", action="store_true", help="Keep polling.")
    parser.add_argument(
        "--concurrency",
        type=int,
        default=1,
        help=f"Deliveries to send at once with --watch (1 to {POOL_SIZE}).",
    )
    args = parser.parse_args()

    # A delivery uses one connection at a time, so the pool never runs out.
    if not 1 <= args.concurrency <= POOL_SIZE:
        parser.error(f"--concurrency must be between 1 and {POOL_SIZE}")
    if args.concurrency > 1 and not args.watch:
        parser.error("--concurrency requires --watch")

    try:
        url = URL(args.webhook_url)
    except InvalidURL:
        parser.error(INVALID_WEBHOOK_URL)
    if url.scheme not in {"http", "https"} or not url.host:
        parser.error(INVALID_WEBHOOK_URL)

    try:
        exit_code = asyncio.run(
            run_worker(
                deliver_one,
                url,
                watch=args.watch,
                idle_message=idle_message,
                concurrency=args.concurrency,
            )
        )
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    raise SystemExit(exit_code)
