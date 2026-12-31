import csv
from collections import Counter

from web_intelligence.classification import classify_article
from web_intelligence.models import ArticleRecord
from web_intelligence.scoring import score_article
from web_intelligence.synthetic_feedback import FIELDNAMES, generate_synthetic_feedback, training_rows, write_synthetic_feedback


def test_synthetic_feedback_generation_is_reproducible_and_writes_expected_columns(tmp_path):
    first = generate_synthetic_feedback(count=80, seed=41)
    second = generate_synthetic_feedback(count=80, seed=41)
    assert first == second

    output = tmp_path / "synthetic" / "feedback.csv"
    written = write_synthetic_feedback(output, count=80, seed=41)
    with output.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        saved = list(reader)
        assert tuple(reader.fieldnames) == FIELDNAMES
    assert len(written) == len(saved) == 80
    assert all(row["data_origin"] == "synthetic" for row in saved)


def test_synthetic_features_and_targets_have_valid_types_ranges_and_variation():
    rows = generate_synthetic_feedback(count=1000, seed=20261231)
    assert len(rows) == 1000
    assert all(set(row) == set(FIELDNAMES) for row in rows)
    assert all(row[field] is not None and row[field] != "" for row in rows for field in FIELDNAMES if field != "human_score")
    assert all(isinstance(row["automated_relevance_score"], int) and 0 <= row["automated_relevance_score"] <= 100 for row in rows)
    assert all(isinstance(row["relevant_keyword_count"], int) and row["relevant_keyword_count"] >= 0 for row in rows)
    assert all(isinstance(row["human_score"], int) and 0 <= row["human_score"] <= 100 for row in rows if row["human_label"] != "Skip")
    assert all(row["human_score"] is None for row in rows if row["human_label"] == "Skip")
    assert all(isinstance(row[field], int) and row[field] in (0, 1) for row in rows for field in FIELDNAMES if field.startswith("category_") or field.endswith("_keyword"))
    assert all(row["data_origin"] == "synthetic" and row["syn_article_id"].startswith("SYN-") for row in rows)
    assert {row["human_label"] for row in rows} == {"Relevant", "Irrelevant", "Skip"}
    assert len({row["automated_relevance_score"] for row in rows}) > 10
    assert len({row["human_score"] for row in rows if row["human_score"] is not None}) > 30


def test_generated_features_match_application_classifier_and_scorer():
    rows = generate_synthetic_feedback(count=100, seed=17)
    for row in rows:
        article = ArticleRecord("synthetic", f"https://synthetic.invalid/article/{row['syn_article_id']}", row["synthetic_title"], "2026-01-01", "2026-01-01")
        classification = classify_article(article)
        categories = set(classification.categories)
        expected_categories = set() if row["categories"] == "Unclassified" else set(row["categories"].split("|"))
        assert categories == expected_categories
        assert row["relevant_keyword_count"] == len({term for matches in (classification.matched_keywords or {}).values() for term in matches})
        assert row["automated_relevance_score"] == score_article(classification).score
        assert all(row[field] == int(category in categories) for category, field in {
            "Artificial Intelligence": "category_artificial_intelligence",
            "Industrial Automation": "category_industrial_automation",
            "Robotics": "category_robotics",
            "Manufacturing": "category_manufacturing",
            "Energy Technology": "category_energy_technology",
            "Engineering Software": "category_engineering_software",
        }.items())


def test_skip_rows_are_excluded_from_classification_and_regression_training():
    rows = generate_synthetic_feedback(count=1000, seed=20261231)
    classification = training_rows(rows, "classification")
    regression = training_rows(rows, "regression")
    skip_count = sum(row["human_label"] == "Skip" for row in rows)

    assert skip_count > 0
    assert len(classification) == len(regression) == len(rows) - skip_count
    assert all(row["human_label"] in {"Relevant", "Irrelevant"} for row in classification + regression)
    assert all(row["human_score"] is not None for row in regression)
    assert {row["human_label"] for row in classification} == {"Relevant", "Irrelevant"}


def test_reviewer_simulation_has_material_disagreements_and_class_variation():
    rows = generate_synthetic_feedback(count=1000, seed=20261231)
    assessed = [row for row in rows if row["human_label"] != "Skip"]
    disagreements = [row for row in assessed if abs(row["automated_relevance_score"] - row["human_score"]) >= 20]
    labels = Counter(row["human_label"] for row in assessed)

    assert labels["Relevant"] > 100
    assert labels["Irrelevant"] > 100
    assert len(disagreements) > 100
    assert any(row["automated_relevance_score"] >= 60 and row["human_label"] == "Irrelevant" for row in assessed)
    assert any(row["automated_relevance_score"] <= 40 and row["human_label"] == "Relevant" for row in assessed)

