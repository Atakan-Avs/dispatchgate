import argparse
import csv
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import cos, pi
from pathlib import Path
from random import Random

START_AT = datetime(2026, 11, 2, tzinfo=UTC)
TOTAL_MINUTES = 30 * 24 * 60
SEED = 42


@dataclass(frozen=True)
class SourceProfile:
    source_id: str
    base_count: int
    peak_hour: int
    daily_amplitude: float
    weekend_factor: float


SOURCES = (
    SourceProfile("source_01", 5, 14, 0.6, 0.7),
    SourceProfile("source_02", 10, 20, 0.5, 1.1),
    SourceProfile("source_03", 20, 12, 0.7, 0.4),
    SourceProfile("source_04", 35, 18, 0.4, 0.9),
    SourceProfile("source_05", 50, 14, 0.6, 0.5),
    SourceProfile("source_06", 75, 16, 0.2, 1.0),
    SourceProfile("source_07", 100, 20, 0.6, 1.2),
    SourceProfile("source_08", 150, 12, 0.5, 0.6),
    SourceProfile("source_09", 250, 15, 0.3, 0.8),
    SourceProfile("source_10", 400, 12, 0.05, 1.0),
)


def generate_count(
    timestamp: datetime,
    source: SourceProfile,
    rng: Random,
    multiplier: float = 1.0,
) -> int:
    hour = timestamp.hour + timestamp.minute / 60

    daily_factor = 1 + source.daily_amplitude * cos(
        2 * pi * (hour - source.peak_hour) / 24
    )

    weekend_factor = source.weekend_factor if timestamp.weekday() >= 5 else 1.0

    expected_count = source.base_count * daily_factor * weekend_factor * multiplier

    rate = max(0.0, rng.gauss(expected_count, expected_count * 0.15))

    return rng.binomialvariate(round(rate * 100), 0.01)


@dataclass(frozen=True)
class Anomaly:
    start_minute: int
    duration: int
    kind: str
    multiplier: float


def generate_anomalies(rng: Random) -> list[Anomaly]:
    total_minutes = TOTAL_MINUTES
    anomalies: list[Anomaly] = []

    for kind in ("spike", "drop", "outage"):
        for _ in range(10):
            if kind == "spike":
                duration = rng.randint(1, 15)
                multiplier = rng.uniform(2.0, 5.0)
            elif kind == "drop":
                duration = rng.randint(5, 30)
                multiplier = rng.uniform(0.1, 0.5)
            else:
                duration = rng.randint(5, 60)
                multiplier = 0.0

            for _ in range(1000):
                start = rng.randint(0, total_minutes - duration)

                if all(
                    start + duration <= anomaly.start_minute
                    or start >= anomaly.start_minute + anomaly.duration
                    for anomaly in anomalies
                ):
                    anomalies.append(Anomaly(start, duration, kind, multiplier))
                    break
            else:
                raise RuntimeError("Could not schedule anomaly.")

    return sorted(anomalies, key=lambda anomaly: anomaly.start_minute)


def generate_dataset(output_path: Path, seed: int = SEED) -> None:
    schedule_rng = Random(seed)
    traffic_rng = Random(seed + 1)

    with output_path.open("x", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)

        writer.writerow(("timestamp", "source_id", "event_count", "is_anomaly"))

        for source in SOURCES:
            anomalies = generate_anomalies(schedule_rng)

            multipliers = {
                minute: anomaly.multiplier
                for anomaly in anomalies
                for minute in range(
                    anomaly.start_minute,
                    anomaly.start_minute + anomaly.duration,
                )
            }

            for minute in range(TOTAL_MINUTES):
                timestamp = START_AT + timedelta(minutes=minute)

                event_count = generate_count(
                    timestamp,
                    source,
                    traffic_rng,
                    multiplier=multipliers.get(minute, 1.0),
                )

                writer.writerow(
                    (
                        timestamp.isoformat(),
                        source.source_id,
                        event_count,
                        int(minute in multipliers),
                    )
                )


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic event traffic.")
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    generate_dataset(args.output, args.seed)


if __name__ == "__main__":
    main()
