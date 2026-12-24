from math import isfinite

from sklearn.ensemble import HistGradientBoostingClassifier  # pyright: ignore[reportMissingTypeStubs]

from ml.features import TrafficFeatures
from ml.train import calculate_scores


def predict_anomaly(
    model: HistGradientBoostingClassifier,
    threshold: float,
    features: TrafficFeatures,
) -> tuple[float, bool]:
    if not isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Invalid anomaly threshold.")

    values = [
        float(features.event_count),
        features.rolling_mean_60,
        features.traffic_ratio,
        features.traffic_z_score,
    ]

    if any(not isfinite(value) for value in values):
        raise ValueError("Invalid feature values.")

    if any(value < 0 for value in values[:3]):
        raise ValueError("Invalid feature values.")

    score = calculate_scores(model, [values])[0]

    if not isfinite(score) or not 0 <= score <= 1:
        raise ValueError("Invalid anomaly score.")

    return score, score >= threshold
