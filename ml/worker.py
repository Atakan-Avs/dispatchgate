import asyncio
from argparse import ArgumentParser
from datetime import UTC, datetime, timedelta
from pathlib import Path
from sys import stderr
from uuid import UUID

from sklearn.ensemble import HistGradientBoostingClassifier  # pyright: ignore[reportMissingTypeStubs]
from sqlalchemy.ext.asyncio import AsyncEngine

from app.async_queries import (
    has_newer_source_analysis,
    insert_event_source_analysis,
    list_missing_source_analysis_minutes,
    lock_active_event_source,
)
from app.database import CONNECTION_ERRORS, create_database_engine
from app.utils.alerts import open_or_extend_alert, resolve_alert
from app.utils.sources import get_source, get_source_traffic, list_sources
from ml.features import calculate_features
from ml.model import load_model
from ml.predict import predict_anomaly

# Below this average the model has no training data and minute-to-minute noise
# looks like an anomaly, so the minute is left unanalyzed.
MIN_EVENTS_PER_MINUTE = 3

# Lets in-flight events and rejection counts of the last minute reach the database.
SETTLE_DELAY = timedelta(seconds=5)

RECONNECT_SECONDS = 5

type Analysis = tuple[datetime, int, float, bool]


async def analyze_source(
    engine: AsyncEngine,
    model: HistGradientBoostingClassifier,
    threshold: float,
    source_id: UUID,
    *,
    end_at: datetime | None = None,
) -> Analysis | None:
    if end_at is None:
        end_at = datetime.now(UTC).replace(second=0, microsecond=0)
    minute = end_at - timedelta(minutes=1)
    start_at = minute - timedelta(minutes=240)

    source = await get_source(engine.connect(), source_id)

    if not source.is_active or source.created_at > start_at:
        return None

    traffic = await get_source_traffic(
        engine.connect(),
        source_id,
        start_at,
        end_at,
    )

    if len(traffic) != 241:
        raise ValueError("Incomplete traffic history.")

    for index, row in enumerate(traffic):
        if row.minute != start_at + timedelta(minutes=index):
            raise ValueError("Invalid traffic history.")

        if row.event_count < 0:
            raise ValueError("Invalid event count.")

    *history, current = [row.event_count + row.rejected_count for row in traffic]

    if sum(history) < MIN_EVENTS_PER_MINUTE * len(history):
        return None

    features = calculate_features(current, history)
    score, is_anomaly = predict_anomaly(model, threshold, features)

    return minute, features.event_count, score, is_anomaly


async def save_analysis(
    engine: AsyncEngine,
    source_id: UUID,
    analysis: Analysis,
    threshold: float,
    model_hash: str,
) -> bool:
    """Save an analysis with its alert change; return False if it was skipped."""
    minute, event_count, score, is_anomaly = analysis

    async with engine.begin() as connection:
        locked = await lock_active_event_source(connection, source_id=source_id)
        if next(locked.all(), None) is None:
            return False

        inserted = await insert_event_source_analysis(
            connection,
            source_id=source_id,
            minute=minute,
            event_count=event_count,
            score=score,
            threshold=threshold,
            is_anomaly=is_anomaly,
            model_hash=model_hash,
        )
        if next(inserted.all(), None) is None:
            return False

        newer = await has_newer_source_analysis(
            connection,
            source_id=source_id,
            minute=minute,
        )
        row = next(newer.all(), None)

        if row is None or row.has_newer_analysis is None:
            raise ValueError("Invalid analysis state.")

        if row.has_newer_analysis:
            return True

        if is_anomaly:
            await open_or_extend_alert(connection, source_id, minute)
        else:
            await resolve_alert(connection, source_id, minute)

    return True


async def analyze_sources(
    engine: AsyncEngine,
    model: HistGradientBoostingClassifier,
    threshold: float,
    model_hash: str,
    end_at: datetime,
) -> None:
    limit = 100
    offset = 0

    while True:
        sources = await list_sources(engine.connect(), limit, offset)

        for source in sources:
            if not source.is_active:
                continue

            async with engine.connect() as connection:
                result = await list_missing_source_analysis_minutes(
                    connection,
                    source_id=source.source_id,
                    start_at=end_at - timedelta(minutes=15),
                    end_at=end_at,
                )
                missing_minutes = [row.minute for row in result.all()]

            for missing_minute in missing_minutes:
                if missing_minute is None:
                    raise ValueError("Invalid analysis minute.")

                result = await analyze_source(
                    engine,
                    model,
                    threshold,
                    source.source_id,
                    end_at=missing_minute + timedelta(minutes=1),
                )

                if result is None:
                    continue

                saved = await save_analysis(
                    engine,
                    source.source_id,
                    result,
                    threshold,
                    model_hash,
                )
                if not saved:
                    continue

                minute, _, score, is_anomaly = result

                print(
                    f"Source: {source.source_id} | "
                    f"Minute: {minute.isoformat()} | "
                    f"Score: {score:.6f} | "
                    f"Anomaly: {is_anomaly}",
                    flush=True,
                )

        if len(sources) < limit:
            break

        offset += limit


async def run_worker(model_path: Path, *, watch: bool = False) -> None:
    model, threshold, model_hash = load_model(model_path)
    engine = create_database_engine()
    last_end_at: datetime | None = None

    try:
        while True:
            settled_at = datetime.now(UTC) - SETTLE_DELAY
            end_at = settled_at.replace(second=0, microsecond=0)

            if last_end_at is None or end_at > last_end_at:
                try:
                    await analyze_sources(engine, model, threshold, model_hash, end_at)
                except CONNECTION_ERRORS as error:
                    if not watch:
                        raise
                    print(f"Database unavailable: {type(error).__name__}", file=stderr)
                    await asyncio.sleep(RECONNECT_SECONDS)
                    continue
                last_end_at = end_at

            if not watch:
                return

            now = datetime.now(UTC)
            next_run = end_at + timedelta(minutes=1) + SETTLE_DELAY
            delay = (next_run - now).total_seconds()
            await asyncio.sleep(max(0.0, delay))
    finally:
        await engine.dispose()


def main() -> None:
    parser = ArgumentParser(description="Analyze DispatchGate source traffic.")
    parser.add_argument("model_path", type=Path)
    parser.add_argument(
        "--watch", action="store_true", help="Analyze traffic every minute."
    )
    args = parser.parse_args()

    try:
        asyncio.run(run_worker(args.model_path, watch=args.watch))
    except KeyboardInterrupt:
        raise SystemExit(130) from None


if __name__ == "__main__":
    main()
