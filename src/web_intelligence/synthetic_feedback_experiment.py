"""Small reproducible RF and PyTorch demonstrations on synthetic feedback."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any

import numpy as np

from .synthetic_feedback import CATEGORY_FEATURES, DEFAULT_OUTPUT

SEED = 20261231
FEATURES = (
    "automated_relevance_score",
    "relevant_keyword_count",
    *CATEGORY_FEATURES.values(),
)
DEFAULT_OUTPUT_DIR = Path("artifacts/synthetic-feedback-demo")


def load_experiment_data(path: str | Path = DEFAULT_OUTPUT) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Load only approved features and task-eligible targets from the CSV."""
    import csv

    classification_rows: list[dict[str, str]] = []
    regression_rows: list[dict[str, str]] = []
    with Path(path).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["human_label"] in {"Relevant", "Irrelevant"}:
                classification_rows.append(row)
                if row["human_score"] != "":
                    regression_rows.append(row)

    def features(rows: list[dict[str, str]]) -> np.ndarray:
        return np.asarray([[float(row[name]) for name in FEATURES] for row in rows], dtype=np.float32)

    class_x = features(classification_rows)
    class_y = np.asarray([1 if row["human_label"] == "Relevant" else 0 for row in classification_rows], dtype=np.int64)
    reg_x = features(regression_rows)
    reg_y = np.asarray([float(row["human_score"]) for row in regression_rows], dtype=np.float32)
    return class_x, class_y, reg_x, reg_y


def _fit_network(x_train: np.ndarray, y_train: np.ndarray, output_count: int, seed: int, epochs: int, classification: bool):
    import torch
    from torch import nn

    class Network(nn.Module):
        def __init__(self, feature_count: int, outputs: int):
            super().__init__()
            self.layers = nn.Sequential(nn.Linear(feature_count, 16), nn.ReLU(), nn.Linear(16, 8), nn.ReLU(), nn.Linear(8, outputs))

        def forward(self, values: torch.Tensor) -> torch.Tensor:
            return self.layers(values)

    torch.manual_seed(seed)
    random.seed(seed)
    # Keep the neural-network path independent from optional scikit-learn
    # imports while matching StandardScaler's per-feature standardization.
    class StandardScaler:
        def fit(self, values: np.ndarray):
            self.mean_ = values.mean(axis=0)
            self.scale_ = values.std(axis=0)
            self.scale_[self.scale_ == 0] = 1.0
            return self

        def transform(self, values: np.ndarray) -> np.ndarray:
            return (values - self.mean_) / self.scale_

    scaler = StandardScaler().fit(x_train)
    train_x = torch.tensor(scaler.transform(x_train), dtype=torch.float32)
    network_targets = y_train if classification else y_train.reshape(-1, 1)
    train_y = torch.tensor(network_targets, dtype=torch.long if classification else torch.float32)
    model = Network(x_train.shape[1], output_count)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
    loss_function = nn.CrossEntropyLoss() if classification else nn.MSELoss()
    model.train()
    for _ in range(epochs):
        optimizer.zero_grad()
        loss = loss_function(model(train_x), train_y)
        loss.backward()
        optimizer.step()
    return model, scaler


def _class_metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, Any]:
    true_positive = int(np.sum((actual == 1) & (predicted == 1)))
    false_positive = int(np.sum((actual == 0) & (predicted == 1)))
    false_negative = int(np.sum((actual == 1) & (predicted == 0)))
    true_negative = int(np.sum((actual == 0) & (predicted == 0)))
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "accuracy": float(np.mean(actual == predicted)),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "confusion_matrix_labels": ["Irrelevant", "Relevant"],
        "confusion_matrix": [[true_negative, false_positive], [false_negative, true_positive]],
    }


def _reg_metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    residuals = actual - predicted
    squared_error = float(np.mean(residuals ** 2))
    total_variance = float(np.sum((actual - np.mean(actual)) ** 2))
    return {
        "mae": float(np.mean(np.abs(residuals))),
        "rmse": float(np.sqrt(squared_error)),
        "r2": float(1 - np.sum(residuals ** 2) / total_variance) if total_variance else 0.0,
    }


def _numpy_split(x: np.ndarray, y: np.ndarray, seed: int, stratified: bool = False):
    """Deterministic 80/20 split for the standalone PyTorch path."""
    rng = np.random.default_rng(seed)
    if stratified:
        train_indices: list[int] = []
        test_indices: list[int] = []
        for label in np.unique(y):
            indices = np.flatnonzero(y == label)
            indices = rng.permutation(indices)
            test_count = max(1, int(np.ceil(len(indices) * 0.2)))
            test_indices.extend(indices[:test_count].tolist())
            train_indices.extend(indices[test_count:].tolist())
        train_indices = rng.permutation(train_indices)
        test_indices = rng.permutation(test_indices)
    else:
        indices = rng.permutation(len(y))
        test_count = int(np.ceil(len(indices) * 0.2))
        test_indices, train_indices = indices[:test_count], indices[test_count:]
    return x[train_indices], x[test_indices], y[train_indices], y[test_indices]


def run_pytorch_experiment(dataset_path: str | Path = DEFAULT_OUTPUT, output_dir: str | Path = DEFAULT_OUTPUT_DIR, seed: int = SEED, epochs: int = 80) -> dict[str, Any]:
    """Run both neural-network demonstrations without importing scikit-learn."""
    import torch

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    class_x, class_y, reg_x, reg_y = load_experiment_data(dataset_path)
    c_x_train, c_x_test, c_y_train, c_y_test = _numpy_split(class_x, class_y, seed, stratified=True)
    r_x_train, r_x_test, r_y_train, r_y_test = _numpy_split(reg_x, reg_y, seed)

    class_net, class_scaler = _fit_network(c_x_train, c_y_train, 2, seed, epochs, classification=True)
    class_net.eval()
    with torch.no_grad():
        class_predictions = class_net(torch.tensor(class_scaler.transform(c_x_test), dtype=torch.float32)).argmax(dim=1).numpy()

    reg_net, reg_scaler = _fit_network(r_x_train, r_y_train, 1, seed, epochs, classification=False)
    reg_net.eval()
    with torch.no_grad():
        reg_predictions = reg_net(torch.tensor(reg_scaler.transform(r_x_test), dtype=torch.float32)).squeeze(1).numpy()

    results = {
        "synthetic_only": True,
        "seed": seed,
        "features": list(FEATURES),
        "classification": {
            "train_rows": len(c_y_train), "test_rows": len(c_y_test),
            "pytorch_feed_forward": _class_metrics(c_y_test, class_predictions),
        },
        "regression": {
            "train_rows": len(r_y_train), "test_rows": len(r_y_test),
            "pytorch_feed_forward": _reg_metrics(r_y_test, reg_predictions),
        },
    }
    torch.save({"state_dict": class_net.state_dict(), "scaler_mean": class_scaler.mean_, "scaler_scale": class_scaler.scale_, "features": FEATURES}, output / "pytorch_classifier.pt")
    torch.save({"state_dict": reg_net.state_dict(), "scaler_mean": reg_scaler.mean_, "scaler_scale": reg_scaler.scale_, "features": FEATURES}, output / "pytorch_regressor.pt")
    (output / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def run_experiment(dataset_path: str | Path = DEFAULT_OUTPUT, output_dir: str | Path = DEFAULT_OUTPUT_DIR, seed: int = SEED, epochs: int = 80) -> dict[str, Any]:
    """Train one simple forest and one small neural net for each target."""
    import torch
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
    from sklearn.model_selection import train_test_split
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    class_x, class_y, reg_x, reg_y = load_experiment_data(dataset_path)
    split = dict(test_size=0.2, random_state=seed)
    c_x_train, c_x_test, c_y_train, c_y_test = train_test_split(class_x, class_y, stratify=class_y, **split)
    r_x_train, r_x_test, r_y_train, r_y_test = train_test_split(reg_x, reg_y, **split)

    forest_classifier = RandomForestClassifier(n_estimators=200, max_depth=5, random_state=seed, n_jobs=1)
    forest_classifier.fit(c_x_train, c_y_train)
    class_net, class_scaler = _fit_network(c_x_train, c_y_train, 2, seed, epochs, classification=True)
    class_net.eval()
    with torch.no_grad():
        class_predictions = class_net(torch.tensor(class_scaler.transform(c_x_test), dtype=torch.float32)).argmax(dim=1).numpy()

    forest_regressor = RandomForestRegressor(n_estimators=200, max_depth=5, random_state=seed, n_jobs=1)
    forest_regressor.fit(r_x_train, r_y_train)
    reg_net, reg_scaler = _fit_network(r_x_train, r_y_train, 1, seed, epochs, classification=False)
    reg_net.eval()
    with torch.no_grad():
        reg_predictions = reg_net(torch.tensor(reg_scaler.transform(r_x_test), dtype=torch.float32)).squeeze(1).numpy()

    results = {
        "synthetic_only": True,
        "seed": seed,
        "features": list(FEATURES),
        "classification": {
            "train_rows": len(c_y_train), "test_rows": len(c_y_test),
            "random_forest": _class_metrics(c_y_test, forest_classifier.predict(c_x_test)),
            "pytorch_feed_forward": _class_metrics(c_y_test, class_predictions),
        },
        "regression": {
            "train_rows": len(r_y_train), "test_rows": len(r_y_test),
            "random_forest": _reg_metrics(r_y_test, forest_regressor.predict(r_x_test)),
            "pytorch_feed_forward": _reg_metrics(r_y_test, reg_predictions),
        },
    }
    import joblib

    joblib.dump(forest_classifier, output / "random_forest_classifier.joblib")
    joblib.dump(forest_regressor, output / "random_forest_regressor.joblib")
    torch.save({"state_dict": class_net.state_dict(), "scaler_mean": class_scaler.mean_, "scaler_scale": class_scaler.scale_, "features": FEATURES}, output / "pytorch_classifier.pt")
    torch.save({"state_dict": reg_net.state_dict(), "scaler_mean": reg_scaler.mean_, "scaler_scale": reg_scaler.scale_, "features": FEATURES}, output / "pytorch_regressor.pt")
    (output / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Run small synthetic human-feedback ML demonstrations.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--models", choices=("all", "pytorch"), default="all", help="Run all four models, or only the two PyTorch models.")
    args = parser.parse_args()
    runner = run_experiment if args.models == "all" else run_pytorch_experiment
    print(json.dumps(runner(args.dataset, args.output_dir, args.seed, args.epochs), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
