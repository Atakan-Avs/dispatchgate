import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.async_queries import (
    create_event_source,
    insert_event_source_analysis,
)
from app.database import create_database_engine


def test_source_analysis_persistence() -> None:
    async def run() -> None:
        engine = create_database_engine()
        source_id = uuid4()
        other_source_id = uuid4()
        minute = datetime(2026, 1, 1, tzinfo=UTC)

        try:
            async with engine.connect() as connection:
                transaction = await connection.begin()

                try:
                    for identifier in (source_id, other_source_id):
                        await create_event_source(
                            connection,
                            source_id=identifier,
                            name=f"test-{identifier.hex}",
                        )

                    result = await insert_event_source_analysis(
                        connection,
                        source_id=source_id,
                        minute=minute,
                        event_count=100,
                        score=0.1,
                        threshold=0.5,
                        is_anomaly=False,
                        model_hash="a" * 64,
                    )
                    assert next(result.all(), None) is not None

                    duplicate = await insert_event_source_analysis(
                        connection,
                        source_id=source_id,
                        minute=minute,
                        event_count=0,
                        score=0.9,
                        threshold=0.5,
                        is_anomaly=True,
                        model_hash="b" * 64,
                    )
                    assert next(duplicate.all(), None) is None

                    for identifier, analysis_minute in (
                        (source_id, minute + timedelta(minutes=1)),
                        (other_source_id, minute),
                    ):
                        result = await insert_event_source_analysis(
                            connection,
                            source_id=identifier,
                            minute=analysis_minute,
                            event_count=0,
                            score=0.9,
                            threshold=0.5,
                            is_anomaly=True,
                            model_hash="a" * 64,
                        )
                        assert next(result.all(), None) is not None

                    result = await connection.execute(
                        text("""
                            SELECT event_count, score, threshold,
                                   is_anomaly, model_hash
                            FROM event_source_analyses
                            WHERE source_id = :source_id
                                AND minute = :minute
                        """),
                        {"source_id": source_id, "minute": minute},
                    )
                    assert tuple(result.one()) == (100, 0.1, 0.5, False, "a" * 64)

                    result = await connection.execute(
                        text("""
                            SELECT count(*)
                            FROM event_source_analyses
                            WHERE source_id IN (:first, :second)
                        """),
                        {"first": source_id, "second": other_source_id},
                    )
                    assert result.scalar_one() == 3
                finally:
                    await transaction.rollback()
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_source_analysis_transaction_rollback() -> None:
    async def run() -> None:
        engine = create_database_engine()
        source_id = uuid4()
        minute = datetime(2026, 1, 1, tzinfo=UTC)

        try:
            with pytest.raises(RuntimeError, match="Transaction failed"):
                async with engine.begin() as connection:
                    await create_event_source(
                        connection,
                        source_id=source_id,
                        name=f"test-{source_id.hex}",
                    )

                    result = await insert_event_source_analysis(
                        connection,
                        source_id=source_id,
                        minute=minute,
                        event_count=0,
                        score=0.9,
                        threshold=0.5,
                        is_anomaly=True,
                        model_hash="a" * 64,
                    )
                    assert next(result.all(), None) is not None

                    raise RuntimeError("Transaction failed")

            async with engine.connect() as connection:
                for table in ("event_source_analyses", "event_sources"):
                    result = await connection.execute(
                        text(
                            f"SELECT count(*) FROM {table} WHERE source_id = :source_id"
                        ),
                        {"source_id": source_id},
                    )
                    assert result.scalar_one() == 0
        finally:
            await engine.dispose()

    asyncio.run(run())
