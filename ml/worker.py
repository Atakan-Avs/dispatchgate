from datetime import UTC, datetime, timedelta
from uuid import UUID

from sklearn.ensemble import HistGradientBoostingClassifier  # pyright: ignore[reportMissingTypeStubs]
from sqlalchemy.ext.asyncio import AsyncEngine

from app.utils.sources import get_source, get_source_traffic
from ml.features import calculate_features
from ml.predict import predict_anomaly


async def analyze_source(
    engine: AsyncEngine,
    model: HistGradientBoostingClassifier,
    threshold: float,
    source_id: UUID,
) -> tuple[datetime, float, bool] | None:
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

    return minute, score, is_anomaly
