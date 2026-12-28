import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import HistGradientBoostingClassifier  # pyright: ignore[reportMissingTypeStubs]
from sqlalchemy import Engine, text

from app.database import create_database_engine
from ml import worker
from ml.features import TrafficFeatures

END_AT = datetime(2026, 1, 2, tzinfo=UTC)
LAST_MINUTE = END_AT - timedelta(minutes=1)
HISTORY_MINUTES = 240


@pytest.fixture
def source_id(database: Engine) -> UUID:
    source_id = uuid4()
    with database.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO event_sources (source_id, name, created_at)
                VALUES (:source_id, 'analyzed-source', '2025-01-01T00:00:00Z')
            """),
            {"source_id": source_id},
        )
    return source_id


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> list[TrafficFeatures]:
    """Replace the model: every minute without events is an anomaly."""
    seen: list[TrafficFeatures] = []

    def predict(
        _model: object, _threshold: float, features: TrafficFeatures
    ) -> tuple[float, bool]:
        seen.append(features)
        return (0.9, True) if features.event_count == 0 else (0.1, False)

    monkeypatch.setattr(worker, "predict_anomaly", predict)
    return seen


def add_events(
    database: Engine, source_id: UUID, start_at: datetime, minutes: int, rate: int
) -> None:
    with database.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO events (
                    event_id, event_type, occurred_at, received_at, payload, source_id
                )
                SELECT gen_random_uuid(), 'page_view', minute, minute, '{}', :source_id
                FROM generate_series(
                    CAST(:start_at AS timestamptz),
                    CAST(:start_at AS timestamptz)
                        + CAST(:minutes AS integer) * interval '1 minute'
                        - interval '1 minute',
                    interval '1 minute'
                ) AS minutes(minute)
                CROSS JOIN generate_series(1, CAST(:rate AS integer))
            """),
            {
                "source_id": source_id,
                "start_at": start_at,
                "minutes": minutes,
                "rate": rate,
            },
        )


def analyze(source_id: UUID, end_at: datetime = END_AT) -> bool:
    async def run() -> bool:
        engine = create_database_engine()
        try:
            analysis = await worker.analyze_source(
                engine,
                HistGradientBoostingClassifier(),
                0.5,
                source_id,
                end_at=end_at,
            )
            if analysis is None:
                return False
            return await worker.save_analysis(
                engine, source_id, analysis, 0.5, "a" * 64
            )
        finally:
            await engine.dispose()

    return asyncio.run(run())


def get_alerts(client: TestClient, source_id: UUID) -> list[dict[str, str | None]]:
    return client.get(
        f"/v1/sources/{source_id}/alerts", headers={"X-API-Key": "m" * 43}
    ).json()


@pytest.mark.parametrize("rate", [0, 2])
def test_low_traffic_is_not_analyzed(
    client: TestClient,
    database: Engine,
    source_id: UUID,
    seen: list[TrafficFeatures],
    rate: int,
) -> None:
    start_at = LAST_MINUTE - timedelta(minutes=HISTORY_MINUTES)
    add_events(database, source_id, start_at, HISTORY_MINUTES, rate)

    assert not analyze(source_id)
    assert seen == []
    assert get_alerts(client, source_id) == []


def test_rejected_requests_count_as_traffic(
    database: Engine, source_id: UUID, seen: list[TrafficFeatures]
) -> None:
    start_at = LAST_MINUTE - timedelta(minutes=HISTORY_MINUTES)
    add_events(database, source_id, start_at, HISTORY_MINUTES + 1, 5)
    with database.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO event_source_rejections (source_id, minute, rejected_count)
                VALUES (:source_id, :minute, 95)
            """),
            {"source_id": source_id, "minute": LAST_MINUTE},
        )

    assert analyze(source_id)
    assert seen[0].event_count == 100
    assert seen[0].rolling_mean_60 == 5


def test_alert_opens_once_and_resolves(
    client: TestClient,
    database: Engine,
    source_id: UUID,
    seen: list[TrafficFeatures],
) -> None:
    start_at = LAST_MINUTE - timedelta(minutes=HISTORY_MINUTES)
    add_events(database, source_id, start_at, HISTORY_MINUTES, 5)
    add_events(database, source_id, END_AT + timedelta(minutes=1), 1, 5)

    for index in range(3):
        assert analyze(source_id, END_AT + timedelta(minutes=index))

    alerts = get_alerts(client, source_id)
    assert len(alerts) == 1
    assert alerts[0]["resolved_at"] is not None


def test_deactivating_source_resolves_alert(
    client: TestClient,
    database: Engine,
    source_id: UUID,
    seen: list[TrafficFeatures],
) -> None:
    start_at = LAST_MINUTE - timedelta(minutes=HISTORY_MINUTES)
    add_events(database, source_id, start_at, HISTORY_MINUTES, 5)
    assert analyze(source_id)
    assert get_alerts(client, source_id)[0]["resolved_at"] is None

    response = client.patch(
        f"/v1/sources/{source_id}",
        json={"is_active": False},
        headers={"X-API-Key": "m" * 43},
    )

    assert response.status_code == 200
    assert get_alerts(client, source_id)[0]["resolved_at"] is not None

    with database.connect() as connection:
        types = connection.execute(
            text("SELECT notification_type FROM alert_notifications ORDER BY 1")
        ).scalars()
        assert list(types) == ["opened", "resolved"]


def test_analysis_is_not_saved_after_deactivation(
    database: Engine, source_id: UUID
) -> None:
    with database.begin() as connection:
        connection.execute(text("UPDATE event_sources SET is_active = false"))

    async def run() -> bool:
        engine = create_database_engine()
        try:
            return await worker.save_analysis(
                engine, source_id, (LAST_MINUTE, 0, 0.9, True), 0.5, "a" * 64
            )
        finally:
            await engine.dispose()

    assert not asyncio.run(run())
