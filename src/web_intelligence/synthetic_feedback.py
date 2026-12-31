"""Reproducible, clearly synthetic human-feedback examples for ML demos."""

from __future__ import annotations

import argparse
import csv
import math
import random
from pathlib import Path
from typing import Iterable

from .classification import CATEGORY_NAMES, classify_article
from .models import ArticleRecord
from .scoring import score_article
from .filtering import DEFAULT_TOPIC_KEYWORDS

DEFAULT_OUTPUT = Path("data/synthetic/synthetic_human_feedback.csv")
MARKET_TERMS = (
    "market outlook", "industrial demand", "investment", "supply chain",
    "industry forecast", "factory expansion", "capital spending", "market strategy",
)
CATEGORY_FEATURES = {
    "Artificial Intelligence": "category_artificial_intelligence",
    "Industrial Automation": "category_industrial_automation",
    "Robotics": "category_robotics",
    "Manufacturing": "category_manufacturing",
    "Energy Technology": "category_energy_technology",
    "Engineering Software": "category_engineering_software",
}
FIELDNAMES = (
    "data_origin", "syn_article_id", "synthetic_title", "automated_relevance_score",
    "categories", "relevant_keyword_count", *CATEGORY_FEATURES.values(),
    "industrial_ai_keyword", "robotics_automation_keyword", "market_intelligence_keyword",
    "human_label", "human_score", "simulated_reviewer_id", "training_eligible",
)
REVIEWER_BIASES = (-0.48, -0.24, 0.0, 0.22, 0.46)


def _sigmoid(value: float) -> float:
    if value >= 0:
        inverse = math.exp(-value)
        return 1 / (1 + inverse)
    exponential = math.exp(value)
    return exponential / (1 + exponential)


def _article_features(index: int, rng: random.Random) -> dict[str, object]:
    title_terms: list[str] = []
    terms_by_topic = tuple((CATEGORY_NAMES[key], terms) for key, terms in DEFAULT_TOPIC_KEYWORDS.items())
    selected_count = 0 if rng.random() < 0.06 else rng.choices((1, 2, 3), weights=(0.55, 0.34, 0.11))[0]
    selected_topics = rng.sample(terms_by_topic, selected_count) if selected_count else []
    for _, terms in selected_topics:
        title_terms.extend(rng.sample(terms, min(len(terms), rng.randint(1, 2))))
    market_count = rng.choices((0, 1, 2), weights=(0.43, 0.43, 0.14))[0]
    market_terms = tuple(rng.sample(MARKET_TERMS, market_count))
    title_terms.extend(market_terms)
    rng.shuffle(title_terms)
    lead_ins = ("Industry update", "New research", "Company announces", "Technology outlook", "Factory report", "Investment brief")
    title = f"{rng.choice(lead_ins)}: " + (" and ".join(title_terms) if title_terms else rng.choice(("regional production outlook", "business expansion plans", "quarterly market report")))
    article = ArticleRecord("synthetic", f"https://synthetic.invalid/article/{index:04d}", title, "2026-01-01", "2026-01-01")
    classification = classify_article(article)
    categories = classification.categories
    matched_terms = {term for terms in (classification.matched_keywords or {}).values() for term in terms}
    automated_score = score_article(classification).score
    category_set = set(categories)
    ai = int("Artificial Intelligence" in category_set)
    automation = int("Industrial Automation" in category_set)
    robotics = int("Robotics" in category_set)
    manufacturing = int("Manufacturing" in category_set)
    industrial_ai = int(bool(ai and (automation or robotics or manufacturing)))
    features: dict[str, object] = {
        "data_origin": "synthetic",
        "syn_article_id": f"SYN-{index:04d}",
        "synthetic_title": title,
        "automated_relevance_score": automated_score,
        "categories": "|".join(categories) if categories else "Unclassified",
        "relevant_keyword_count": len(matched_terms),
        **{field: int(category in category_set) for category, field in CATEGORY_FEATURES.items()},
        "industrial_ai_keyword": industrial_ai,
        "robotics_automation_keyword": int(bool(automation or robotics)),
        "market_intelligence_keyword": int(any(term in title.casefold() for term in MARKET_TERMS)),
    }
    return features


def generate_synthetic_feedback(count: int = 1000, seed: int = 20261231, skip_rate: float = 0.035) -> list[dict[str, object]]:
    """Generate synthetic article features and independently simulated assessments."""
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError("count must be a non-negative integer")
    if not 0 <= skip_rate < 1:
        raise ValueError("skip_rate must be in [0, 1)")
    rng = random.Random(seed)
    rows = []
    for index in range(1, count + 1):
        features = _article_features(index, rng)
        rows.append({**features, **simulate_reviewer(features, rng, skip_rate)})
    return rows


def simulate_reviewer(features: dict[str, object], rng: random.Random, skip_rate: float = 0.035) -> dict[str, object]:
    """Simulate a reviewer from article characteristics, independently of auto score."""
    ai = int(features["category_artificial_intelligence"])
    automation = int(features["category_industrial_automation"])
    robotics = int(features["category_robotics"])
    manufacturing = int(features["category_manufacturing"])
    energy = int(features["category_energy_technology"])
    software = int(features["category_engineering_software"])
    keyword_count = int(features["relevant_keyword_count"])
    market = int(features["market_intelligence_keyword"])
    industrial_ai = int(features["industrial_ai_keyword"])
    reviewer_id = rng.randrange(len(REVIEWER_BIASES)) + 1
    reviewer_bias = REVIEWER_BIASES[reviewer_id - 1]
    label_logit = (
        -1.55 + 0.82 * ai + 0.62 * automation + 0.53 * robotics + 0.34 * manufacturing
        + 0.32 * energy + 0.18 * software + 0.78 * market + 0.13 * keyword_count
        + 0.36 * industrial_ai + reviewer_bias + rng.gauss(0, 0.72)
    )
    score_logit = (
        -0.95 + 0.60 * ai + 0.76 * automation + 0.67 * robotics + 0.36 * manufacturing
        + 0.22 * energy + 0.14 * software + 0.88 * market + 0.105 * keyword_count
        + 0.42 * industrial_ai + reviewer_bias + rng.gauss(0, 0.82)
    )
    skip = rng.random() < skip_rate
    return {
        "human_label": "Skip" if skip else "Relevant" if rng.random() < _sigmoid(label_logit) else "Irrelevant",
        "human_score": None if skip else round(100 * _sigmoid(score_logit)),
        "simulated_reviewer_id": f"SIM-R{reviewer_id}",
        "training_eligible": not skip,
    }


def training_rows(rows: Iterable[dict[str, object]], target: str) -> list[dict[str, object]]:
    """Return supervised examples, excluding all Skip assessments."""
    if target not in {"classification", "regression"}:
        raise ValueError("target must be 'classification' or 'regression'")
    eligible = [row for row in rows if row["human_label"] in {"Relevant", "Irrelevant"}]
    if target == "regression":
        eligible = [row for row in eligible if row["human_score"] is not None]
    return eligible


def write_synthetic_feedback(path: str | Path = DEFAULT_OUTPUT, count: int = 1000, seed: int = 20261231) -> list[dict[str, object]]:
    rows = generate_synthetic_feedback(count=count, seed=seed)
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a synthetic human-feedback dataset for ML demonstrations.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261231)
    arguments = parser.parse_args()
    rows = write_synthetic_feedback(arguments.output, arguments.count, arguments.seed)
    print(f"Wrote {len(rows)} synthetic article assessments to {arguments.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
