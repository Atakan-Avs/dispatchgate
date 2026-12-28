import asyncio
from argparse import ArgumentParser
from datetime import UTC, datetime, timedelta
from pathlib import Path
from sys import stderr
from uuid import UUID, uuid4

from sklearn.ensemble import HistGradientBoostingClassifier  # pyright: ignore[reportMissingTypeStubs]
from sqlalchemy.ext.asyncio import AsyncEngine

from app.async_queries import (
    has_newer_source_analysis,
    insert_alert_notification,
    insert_event_source_alert,
    insert_event_source_analysis,
    list_missing_source_analysis_minutes,
    lock_event_source,
    resolve_event_source_alert,
    update_event_source_alert,
)
from app.database import CONNECTION_ERRORS, create_database_engine
from app.utils.sources import get_source, get_source_traffic, list_sources
from ml.features import calculate_features
from ml.model import load_model
from ml.predict import predict_anomaly

RECONNECT_SECONDS = 5


async def analyze_source(
    engine: AsyncEngine,
    model: HistGradientBoostingClassifier,
    threshold: float,
    source_id: UUID,
    *,
    end_at: datetime | None = None,
) -> tuple[datetime, int, float, bool] | None:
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

    history = [row.event_count for row in traffic[:-1]]
    features = calculate_features(traffic[-1].event_count, history)
    score, is_anomaly = predict_anomaly(model, threshold, features)

    return minute, features.event_count, score, is_anomaly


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

                minute, event_count, score, is_anomaly = result

                async with engine.begin() as connection:
                    locked = await lock_event_source(
                        connection,
                        source_id=source.source_id,
                    )
                    if next(locked.all(), None) is None:
                        continue

                    inserted = await insert_event_source_analysis(
                        connection,
                        source_id=source.source_id,
                        minute=minute,
                        event_count=event_count,
                        score=score,
                        threshold=threshold,
                        is_anomaly=is_anomaly,
                        model_hash=model_hash,
                    )
                    if next(inserted.all(), None) is None:
                        continue

                    newer = await has_newer_source_analysis(
                        connection,
                        source_id=source.source_id,
                        minute=minute,
                    )
                    row = next(newer.all(), None)

                    if row is None or row.has_newer_analysis is None:
                        raise ValueError("Invalid analysis state.")

                    if not row.has_newer_analysis:
                        if is_anomaly:
                            updated = await update_event_source_alert(
                                connection,
                                source_id=source.source_id,
                                minute=minute,
                            )
                            if next(updated.all(), None) is None:
                                alert_id = uuid4()
                                await insert_event_source_alert(
                                    connection,
                                    alert_id=alert_id,
                                    source_id=source.source_id,
                                    minute=minute,
                                )
                                await insert_alert_notification(
                                    connection,
                                    notification_id=uuid4(),
                                    alert_id=alert_id,
                                    notification_type="opened",
                                )
                        else:
                            resolved = await resolve_event_source_alert(
                                connection,
                                source_id=source.source_id,
                                minute=minute,
                            )
                            alert = next(resolved.all(), None)

                            if alert is not None:
                                await insert_alert_notification(
                                    connection,
                                    notification_id=uuid4(),
                                    alert_id=alert.alert_id,
                                    notification_type="resolved",
                                )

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
            now = datetime.now(UTC)
            end_at = now.replace(second=0, microsecond=0)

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
            next_run = end_at + timedelta(minutes=1)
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
