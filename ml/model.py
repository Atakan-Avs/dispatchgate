import pickle
from hashlib import sha256
from importlib.metadata import version
from math import isfinite
from pathlib import Path
from typing import cast

from sklearn.ensemble import HistGradientBoostingClassifier  # pyright: ignore[reportMissingTypeStubs]

FEATURE_NAMES = (
    "event_count",
    "rolling_mean_60",
    "traffic_ratio",
    "traffic_z_score",
)


def validate_model(model: HistGradientBoostingClassifier) -> None:
    feature_count = getattr(model, "n_features_in_", None)
    classes = getattr(model, "classes_", None)

    if feature_count is None or classes is None:
        raise ValueError("Model must be fitted.")

    if feature_count != len(FEATURE_NAMES):
        raise ValueError("Invalid model feature count.")

    if classes.tolist() != [0, 1]:
        raise ValueError("Invalid model classes.")


def save_model(
    model: HistGradientBoostingClassifier,
    threshold: float,
    output_path: Path,
) -> None:
    if not isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Invalid anomaly threshold.")

    validate_model(model)

    artifact = {
        "model": model,
        "threshold": float(threshold),
        "feature_names": FEATURE_NAMES,
        "sklearn_version": version("scikit-learn"),
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_created = False

    try:
        with output_path.open("xb") as file:
            output_created = True
            pickle.dump(artifact, file)
    except BaseException:
        if output_created:
            output_path.unlink(missing_ok=True)
        raise


def load_model(
    input_path: Path,
) -> tuple[HistGradientBoostingClassifier, float, str]:
    """Load a trusted, locally generated model file."""
    content = input_path.read_bytes()
    model_hash = sha256(content).hexdigest()
    data: object = pickle.loads(content)

    if not isinstance(data, dict):
        raise ValueError("Invalid model artifact.")

    artifact = cast(dict[str, object], data)

    if artifact.get("sklearn_version") != version("scikit-learn"):
        raise ValueError("Incompatible scikit-learn version.")

    if artifact.get("feature_names") != FEATURE_NAMES:
        raise ValueError("Incompatible model features.")

    model = artifact.get("model")
    threshold = artifact.get("threshold")

    if not isinstance(model, HistGradientBoostingClassifier):
        raise ValueError("Invalid model type.")

    if not isinstance(threshold, float):
        raise ValueError("Invalid anomaly threshold.")

    if not isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Invalid anomaly threshold.")

    validate_model(model)

    return model, threshold, model_hash
