import argparse
import csv
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path
from typing import Literal

from ml.generate_dataset import START_AT, TOTAL_MINUTES

TRAIN_END = START_AT + timedelta(minutes=TOTAL_MINUTES * 60 // 100)
VALIDATION_END = START_AT + timedelta(minutes=TOTAL_MINUTES * 80 // 100)
DATASET_END = START_AT + timedelta(minutes=TOTAL_MINUTES)


def is_anomaly(
    traffic_ratio: float,
    lower_threshold: float,
    upper_threshold: float,
) -> bool:
    return traffic_ratio < lower_threshold or traffic_ratio > upper_threshold


def calculate_metrics(
    true_positives: int,
    false_positives: int,
    false_negatives: int,
) -> tuple[float, float, float]:
    precision_total = true_positives + false_positives
    recall_total = true_positives + false_negatives

    precision = true_positives / precision_total if precision_total else 0.0
    recall = true_positives / recall_total if recall_total else 0.0

    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    return precision, recall, f1


def get_split(
    timestamp: datetime,
) -> Literal["train", "validation", "test"]:
    if timestamp.utcoffset() != timedelta(0):
        raise ValueError("Timestamp must be UTC.")

    if not START_AT <= timestamp < DATASET_END:
        raise ValueError("Timestamp outside dataset range.")

    if timestamp < TRAIN_END:
        return "train"

    if timestamp < VALIDATION_END:
        return "validation"

    return "test"


def load_samples(
    input_path: Path,
    split: Literal["train", "validation", "test"],
) -> list[tuple[float, bool]]:
    samples: list[tuple[float, bool]] = []

    with input_path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)

        if reader.fieldnames != [
            "timestamp",
            "source_id",
            "event_count",
            "rolling_mean_60",
            "traffic_ratio",
            "traffic_z_score",
            "is_anomaly",
        ]:
            raise ValueError("Invalid feature dataset columns.")

        for row in reader:
            timestamp = datetime.fromisoformat(row["timestamp"])

            if get_split(timestamp) != split:
                continue

            ratio = float(row["traffic_ratio"])
            label = int(row["is_anomaly"])

            if not isfinite(ratio) or ratio < 0:
                raise ValueError("Invalid traffic ratio.")

            if label not in (0, 1):
                raise ValueError("Invalid anomaly label.")

            samples.append((ratio, bool(label)))

    if not samples:
        raise ValueError("No samples found for the selected split.")

    return samples


def evaluate(
    samples: list[tuple[float, bool]],
    lower_threshold: float,
    upper_threshold: float,
) -> tuple[int, int, int, int]:
    if not samples:
        raise ValueError("No samples to evaluate.")

    if (
        not isfinite(lower_threshold)
        or not isfinite(upper_threshold)
        or not 0 <= lower_threshold < upper_threshold
    ):
        raise ValueError("Invalid thresholds.")

    true_positives = 0
    false_positives = 0
    false_negatives = 0
    true_negatives = 0

    for ratio, label in samples:
        prediction = is_anomaly(
            ratio,
            lower_threshold,
            upper_threshold,
        )

        if prediction and label:
            true_positives += 1
        elif prediction:
            false_positives += 1
        elif label:
            false_negatives += 1
        else:
            true_negatives += 1

    return (
        true_positives,
        false_positives,
        false_negatives,
        true_negatives,
    )


def select_thresholds(
    samples: list[tuple[float, bool]],
) -> tuple[float, float]:
    lower_thresholds = (0.1, 0.2, 0.3, 0.4, 0.5)
    upper_thresholds = (1.5, 2.0, 2.5, 3.0, 4.0)

    best_lower = lower_thresholds[0]
    best_upper = upper_thresholds[0]
    best_f1 = -1.0

    for lower in lower_thresholds:
        for upper in upper_thresholds:
            tp, fp, fn, _ = evaluate(samples, lower, upper)
            _, _, f1 = calculate_metrics(tp, fp, fn)

            if f1 > best_f1:
                best_f1 = f1
                best_lower = lower
                best_upper = upper

    return best_lower, best_upper


def print_results(
    name: str,
    samples: list[tuple[float, bool]],
    lower_threshold: float,
    upper_threshold: float,
) -> None:
    tp, fp, fn, tn = evaluate(
        samples,
        lower_threshold,
        upper_threshold,
    )

    precision, recall, f1 = calculate_metrics(tp, fp, fn)

    normal_count = fp + tn
    false_positive_rate = fp / normal_count if normal_count else 0.0

    print(f"\n{name}")
    print(f"Samples: {len(samples)}")
    print(f"TP: {tp}")
    print(f"FP: {fp}")
    print(f"FN: {fn}")
    print(f"TN: {tn}")
    print(f"Precision: {precision:.4%}")
    print(f"Recall: {recall:.4%}")
    print(f"F1: {f1:.4%}")
    print(f"False positive rate: {false_positive_rate:.4%}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the traffic anomaly baseline.",
    )
    parser.add_argument("input", type=Path)
    args = parser.parse_args()

    validation = load_samples(args.input, "validation")
    lower, upper = select_thresholds(validation)

    print(f"Lower threshold: {lower}")
    print(f"Upper threshold: {upper}")

    print_results("Validation results", validation, lower, upper)

    del validation

    test = load_samples(args.input, "test")
    print_results("Test results", test, lower, upper)


if __name__ == "__main__":
    main()
