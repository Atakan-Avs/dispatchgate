"""Count rate-limited requests so traffic analysis sees the real demand.

Counts are kept in memory and saved once per interval, so a flood of rejected
requests does not turn into a flood of database writes.
"""

import asyncio
from collections import Counter
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from logging import getLogger
from uuid import UUID

from fastapi import FastAPI

from app.async_queries import record_source_rejections
from app.database import CONNECTION_ERRORS, get_database_engine

SAVE_INTERVAL_SECONDS = 1

type Rejections = Counter[tuple[UUID, datetime]]

logger = getLogger(__name__)


def count_rejection(rejections: Rejections, source_id: UUID) -> None:
    minute = datetime.now(UTC).replace(second=0, microsecond=0)
    rejections[source_id, minute] += 1


async def save_rejections(application: FastAPI) -> None:
    rejections: Rejections = application.state.rejections
    pending = rejections.copy()

    if not pending:
        return

    try:
        async with get_database_engine(application).begin() as connection:
            # A fixed order prevents deadlocks between API processes.
            for (source_id, minute), rejected_count in sorted(pending.items()):
                await record_source_rejections(
                    connection,
                    source_id=source_id,
                    minute=minute,
                    rejected_count=rejected_count,
                )
    except CONNECTION_ERRORS as error:
        logger.warning("Could not save rejections: %s", type(error).__name__)
        return

    # In-place subtraction keeps requests counted while saving.
    rejections -= pending


async def _save_periodically(application: FastAPI) -> None:
    while True:
        await asyncio.sleep(SAVE_INTERVAL_SECONDS)
        await save_rejections(application)


@asynccontextmanager
async def rejection_recorder(application: FastAPI) -> AsyncGenerator[None]:
    application.state.rejections = Counter()
    task = asyncio.create_task(_save_periodically(application))

    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        await save_rejections(application)
