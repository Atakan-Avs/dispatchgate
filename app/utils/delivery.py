"""Shared command and polling loop of the webhook delivery workers."""

import asyncio
from argparse import ArgumentParser
from collections.abc import Awaitable, Callable
from sys import stderr

from httpx2 import URL, AsyncClient, InvalidURL
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import WebhookSettings
from app.database import CONNECTION_ERRORS, create_database_engine
from app.err import INVALID_WEBHOOK_URL
from app.utils.signature import WebhookSignature

IDLE_SECONDS = 1
RECONNECT_SECONDS = 5

type DeliverOne = Callable[[AsyncEngine, AsyncClient, URL], Awaitable[int | None]]


async def run_worker(
    deliver_one: DeliverOne, url: URL, *, watch: bool, idle_message: str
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

            while True:
                try:
                    result = await deliver_one(engine, client, url)
                except CONNECTION_ERRORS as error:
                    print(f"Database unavailable: {type(error).__name__}", file=stderr)
                    await asyncio.sleep(RECONNECT_SECONDS)
                    continue

                if result is None:
                    await asyncio.sleep(IDLE_SECONDS)
    finally:
        await engine.dispose()


def run_command(
    deliver_one: DeliverOne, *, description: str, idle_message: str
) -> None:
    parser = ArgumentParser(description=description)
    parser.add_argument("webhook_url")
    parser.add_argument("--watch", action="store_true", help="Keep polling.")
    args = parser.parse_args()

    try:
        url = URL(args.webhook_url)
    except InvalidURL:
        parser.error(INVALID_WEBHOOK_URL)
    if url.scheme not in {"http", "https"} or not url.host:
        parser.error(INVALID_WEBHOOK_URL)

    try:
        exit_code = asyncio.run(
            run_worker(deliver_one, url, watch=args.watch, idle_message=idle_message)
        )
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    raise SystemExit(exit_code)
