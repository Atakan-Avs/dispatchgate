import argparse
import csv
from collections.abc import Iterable
from datetime import datetime
from math import isfinite
from pathlib import Path
from typing import Literal, cast

from sklearn.ensemble import HistGradientBoostingClassifier  # pyright: ignore[reportMissingTypeStubs]

from ml.baseline import calculate_metrics, get_split
from ml.model import save_model


def load_data(
    input_path: Path,
    split: Literal["train", "validation", "test"] | None,
) -> tuple[list[list[float]], list[int]]:
    features: list[list[float]] = []
    labels: list[int] = []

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

            row_split = get_split(timestamp)

            if split is not None and row_split != split:
                continue

            values = [
                float(row["event_count"]),
                float(row["rolling_mean_60"]),
                float(row["traffic_ratio"]),
                float(row["traffic_z_score"]),
            ]

            if any(not isfinite(value) for value in values):
                raise ValueError("Invalid feature values.")

            if any(value < 0 for value in values[:3]):
                raise ValueError("Invalid feature values.")

            label = int(row["is_anomaly"])

            if label not in (0, 1):
                raise ValueError("Invalid anomaly label.")

            features.append(values)
            labels.append(label)

    if not features:
        raise ValueError("No samples found for the selected split.")

    return features, labels


def load_datasets(
    input_paths: list[Path],
    split: Literal["train", "validation", "test"],
) -> tuple[list[list[float]], list[int]]:
    features: list[list[float]] = []
    labels: list[int] = []

    for input_path in input_paths:
        dataset_features, dataset_labels = load_data(input_path, split)
        features.extend(dataset_features)
        labels.extend(dataset_labels)

    return features, labels


def train_model(
    features: list[list[float]],
    labels: list[int],
) -> HistGradientBoostingClassifier:
    if set(labels) != {0, 1}:
        raise ValueError("Training requires both anomaly classes.")

    model = HistGradientBoostingClassifier(
        max_iter=50,
        learning_rate=0.1,
        max_depth=5,
        min_samples_leaf=100,
        class_weight=None,
        random_state=42,
        early_stopping=False,  # pyright: ignore[reportArgumentType]
    )

    model.fit(features, labels)  # pyright: ignore[reportUnknownMemberType]

    return model


def calculate_scores(
    model: HistGradientBoostingClassifier,
    features: list[list[float]],
) -> list[float]:
    probabilities = cast(
        Iterable[float],
        model.predict_proba(features)[:, 1],  # pyright: ignore[reportUnknownMemberType]
    )
    return [float(value) for value in probabilities]


def evaluate(
    scores: list[float],
    labels: list[int],
    threshold: float,
) -> tuple[int, int, int, int]:
    if not scores or len(scores) != len(labels):
        raise ValueError("Invalid evaluation samples.")

    if not isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Invalid anomaly threshold.")

    true_positives = 0
    false_positives = 0
    false_negatives = 0
    true_negatives = 0

    for score, label in zip(scores, labels, strict=True):
        if not isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Invalid anomaly score.")

        if label not in (0, 1):
            raise ValueError("Invalid anomaly label.")

        prediction = score >= threshold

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


def select_threshold(
    scores: list[float],
    labels: list[int],
) -> float:
    if not scores or len(scores) != len(labels):
        raise ValueError("Invalid evaluation samples.")

    if any(not isfinite(score) or not 0 <= score <= 1 for score in scores):
        raise ValueError("Invalid anomaly score.")

    if any(label not in (0, 1) for label in labels):
        raise ValueError("Invalid anomaly label.")

    if set(labels) != {0, 1}:
        raise ValueError("Validation requires both anomaly classes.")

    samples = sorted(zip(scores, labels, strict=True), reverse=True)
    total_positives = sum(labels)
    total_negatives = len(labels) - total_positives

    tp = 0
    fp = 0
    best_threshold: float | None = None
    best_rank: tuple[float, float, int, float] | None = None

    for index, (score, label) in enumerate(samples):
        tp += label
        fp += 1 - label

        if index + 1 < len(samples) and samples[index + 1][0] == score:
            continue

        fn = total_positives - tp
        precision, recall, f1 = calculate_metrics(tp, fp, fn)
        false_positive_rate = fp / total_negatives

        if precision < 0.90 or f1 < 0.84 or false_positive_rate > 0.0015:
            continue

        rank = (recall, f1, -fp, score)

        if best_rank is None or rank > best_rank:
            best_rank = rank
            best_threshold = score

    if best_threshold is None:
        raise ValueError("No threshold satisfies the validation constraints.")

    return best_threshold


def print_results(
    name: str,
    scores: list[float],
    labels: list[int],
    threshold: float,
) -> None:
    tp, fp, fn, tn = evaluate(scores, labels, threshold)
    precision, recall, f1 = calculate_metrics(tp, fp, fn)

    false_positive_rate = fp / (fp + tn) if fp + tn else 0.0

    print(f"\n{name}")
    print(f"Samples: {len(scores)}")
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
        description="Train and evaluate a traffic anomaly model."
    )
    parser.add_argument("input_paths", type=Path, nargs="+")
    parser.add_argument("--evaluation-path", type=Path)
    parser.add_argument("--model-output", type=Path)
    args = parser.parse_args()

    input_paths = [path.resolve() for path in args.input_paths]

    if len(set(input_paths)) != len(input_paths):
        parser.error("Duplicate training dataset paths.")

    evaluation_path = args.evaluation_path

    if evaluation_path is not None:
        evaluation_path = evaluation_path.resolve()

        if evaluation_path in input_paths:
            parser.error("Evaluation dataset must be separate.")

    train_features, train_labels = load_datasets(input_paths, "train")

    print(f"Training samples: {len(train_features)}")

    model = train_model(train_features, train_labels)

    del train_features, train_labels

    validation_features, validation_labels = load_datasets(input_paths, "validation")

    validation_scores = calculate_scores(model, validation_features)

    del validation_features

    threshold = select_threshold(validation_scores, validation_labels)

    print(f"Selected threshold: {threshold!r}")

    print_results(
        "Validation",
        validation_scores,
        validation_labels,
        threshold,
    )

    del validation_scores, validation_labels

    if evaluation_path is None:
        test_features, test_labels = load_datasets(input_paths, "test")
        evaluation_name = "Test"
    else:
        test_features, test_labels = load_data(evaluation_path, None)
        evaluation_name = "Independent evaluation"

    test_scores = calculate_scores(model, test_features)

    del test_features

    print_results(
        evaluation_name,
        test_scores,
        test_labels,
        threshold,
    )

    if args.model_output is not None:
        save_model(model, threshold, args.model_output)
        print(f"Model saved: {args.model_output}")


if __name__ == "__main__":
    main()
