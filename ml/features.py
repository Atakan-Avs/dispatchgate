import argparse
import csv
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import sqrt
from pathlib import Path


@dataclass(frozen=True)
class TrafficFeatures:
    event_count: int
    rolling_mean_60: float
    traffic_ratio: float
    traffic_z_score: float


def calculate_features(
    event_count: int,
    history: list[int],
) -> TrafficFeatures:
    if len(history) < 60:
        raise ValueError("At least 60 minutes of history required.")

    recent = history[-60:]
    rolling_mean = sum(recent) / 60
    variance = sum((value - rolling_mean) ** 2 for value in recent) / 60
    standard_deviation = sqrt(variance)

    return TrafficFeatures(
        event_count=event_count,
        rolling_mean_60=rolling_mean,
        traffic_ratio=(event_count + 1) / (rolling_mean + 1),
        traffic_z_score=(event_count - rolling_mean) / max(standard_deviation, 1.0),
    )


def process_traffic(
    source_id: str,
    event_count: int,
    histories: dict[str, deque[int]],
) -> TrafficFeatures | None:
    history = histories.setdefault(source_id, deque(maxlen=240))

    features = None

    if len(history) == 240:
        features = calculate_features(event_count, list(history))

    history.append(event_count)

    return features


def build_features(input_path: Path, output_path: Path) -> None:
    histories: dict[str, deque[int]] = {}
    last_timestamps: dict[str, datetime] = {}

    output_created = False

    try:
        with (
            input_path.open(encoding="utf-8", newline="") as source,
            output_path.open("x", encoding="utf-8", newline="") as target,
        ):
            output_created = True
            reader = csv.DictReader(source)
            writer = csv.writer(target)

            if reader.fieldnames != [
                "timestamp",
                "source_id",
                "event_count",
                "is_anomaly",
            ]:
                raise ValueError("Invalid dataset columns.")

            writer.writerow(
                (
                    "timestamp",
                    "source_id",
                    "event_count",
                    "rolling_mean_60",
                    "traffic_ratio",
                    "traffic_z_score",
                    "is_anomaly",
                )
            )

            for row in reader:
                timestamp = datetime.fromisoformat(row["timestamp"])
                source_id = row["source_id"]
                event_count = int(row["event_count"])
                is_anomaly = int(row["is_anomaly"])

                if timestamp.utcoffset() != timedelta(0):
                    raise ValueError("Timestamp must be UTC.")

                if timestamp.second or timestamp.microsecond:
                    raise ValueError("Timestamp must be minute-aligned.")

                if not source_id or event_count < 0:
                    raise ValueError("Invalid traffic observation.")

                if is_anomaly not in (0, 1):
                    raise ValueError("Invalid anomaly label.")

                previous = last_timestamps.get(source_id)

                if previous is not None:
                    if timestamp - previous != timedelta(minutes=1):
                        raise ValueError("Traffic history must be continuous.")

                last_timestamps[source_id] = timestamp

                features = process_traffic(source_id, event_count, histories)

                if features is None:
                    continue

                writer.writerow(
                    (
                        timestamp.isoformat(),
                        source_id,
                        features.event_count,
                        features.rolling_mean_60,
                        features.traffic_ratio,
                        features.traffic_z_score,
                        is_anomaly,
                    )
                )

    except BaseException:
        if output_created:
            output_path.unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build traffic features from a dataset."
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    build_features(args.input, args.output)


if __name__ == "__main__":
    main()
