import builtins

from web_intelligence.synthetic_feedback_experiment import FEATURES, load_experiment_data, run_pytorch_experiment
from web_intelligence.synthetic_feedback import write_synthetic_feedback


def test_experiment_loader_uses_only_approved_features_and_filters_skip_rows(tmp_path):
    dataset = tmp_path / "feedback.csv"
    rows = write_synthetic_feedback(dataset, count=100, seed=13)
    class_x, class_y, reg_x, reg_y = load_experiment_data(dataset)

    skip_count = sum(row["human_label"] == "Skip" for row in rows)
    assert class_x.shape == (100 - skip_count, len(FEATURES))
    assert reg_x.shape == (100 - skip_count, len(FEATURES))
    assert class_x.dtype.name == "float32"
    assert class_y.dtype.name == "int64"
    assert reg_y.dtype.name == "float32"
    assert set(class_y.tolist()) <= {0, 1}
    assert reg_y.min() >= 0 and reg_y.max() <= 100
    assert "data_origin" not in FEATURES
    assert "syn_article_id" not in FEATURES
    assert "simulated_reviewer_id" not in FEATURES
    assert "training_eligible" not in FEATURES
    assert "human_label" not in FEATURES
    assert "human_score" not in FEATURES
    assert all(row["human_label"] != "Skip" for row in rows if row["human_score"] is not None and row["training_eligible"])


def test_pytorch_experiment_runs_without_importing_sklearn(tmp_path, monkeypatch):
    dataset = tmp_path / "feedback.csv"
    write_synthetic_feedback(dataset, count=120, seed=13)
    original_import = builtins.__import__

    def import_without_sklearn(name, *args, **kwargs):
        if name == "sklearn" or name.startswith("sklearn."):
            raise AssertionError("PyTorch-only experiment attempted to import scikit-learn")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_sklearn)
    output = tmp_path / "models"
    results = run_pytorch_experiment(dataset, output, seed=13, epochs=1)

    assert set(results["classification"]) == {"train_rows", "test_rows", "pytorch_feed_forward"}
    assert set(results["regression"]) == {"train_rows", "test_rows", "pytorch_feed_forward"}
    assert (output / "pytorch_classifier.pt").is_file()
    assert (output / "pytorch_regressor.pt").is_file()
    assert (output / "results.json").is_file()
