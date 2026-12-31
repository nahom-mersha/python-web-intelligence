"""Deterministic, explainable relevance scoring for classified articles."""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping

from .classification import ClassificationResult
from .models import ArticleRecord


DEFAULT_CATEGORY_WEIGHTS: dict[str, int] = {
    "Artificial Intelligence": 15,
    "Industrial Automation": 30,
    "Robotics": 25,
    "Manufacturing": 25,
    "Energy Technology": 15,
    "Engineering Software": 15,
}
INDUSTRIAL_PRIORITY_CATEGORIES = frozenset({"Industrial Automation", "Robotics", "Manufacturing"})
TITLE_KEYWORD_POINTS = 5
INDUSTRIAL_RELEVANCE_BONUS = 10


def scoring_methodology() -> dict[str, object]:
    """Return the active scoring rules for user-facing documentation."""
    return {
        "category_weights": dict(DEFAULT_CATEGORY_WEIGHTS),
        "industrial_priority_categories": tuple(sorted(INDUSTRIAL_PRIORITY_CATEGORIES)),
        "title_keyword_points": TITLE_KEYWORD_POINTS,
        "title_keyword_cap": 20,
        "industrial_bonus": INDUSTRIAL_RELEVANCE_BONUS,
        "minimum_score": 0,
        "maximum_score": 100,
        "keyword_matching": "Case-insensitive substring match in the article title; each distinct matched keyword contributes once.",
    }


@dataclass(frozen=True)
class ScoringResult:
    article: ArticleRecord
    score: int
    matched_factors: tuple[str, ...] = ()
    explanation: str = ""


def score_article(
    classification: ClassificationResult,
    category_weights: Mapping[str, int] = DEFAULT_CATEGORY_WEIGHTS,
    title_keyword_points: int = TITLE_KEYWORD_POINTS,
    industrial_bonus: int = INDUSTRIAL_RELEVANCE_BONUS,
) -> ScoringResult:
    """Score a classification result from 0 to 100 without changing the article."""
    article = classification.article
    if not isinstance(article, ArticleRecord):
        return ScoringResult(article, 0, ("malformed article record",), "Score 0: malformed article record.")
    if not isinstance(article.title, str) or not article.title.strip() or not isinstance(article.url, str) or not article.url.strip():
        return ScoringResult(article, 0, ("missing title or URL",), "Score 0: missing title or URL.")
    if classification.error:
        return ScoringResult(article, 0, (classification.error,), f"Score 0: {classification.error}.")

    factors: list[str] = []
    score = 0
    for category in classification.categories:
        weight = max(0, int(category_weights.get(category, 0)))
        if weight:
            score += weight
            factors.append(f"category={category} (+{weight})")

    title = article.title.casefold()
    title_matches: list[str] = []
    for category, keywords in (classification.matched_keywords or {}).items():
        for keyword in keywords:
            if keyword.casefold() in title and keyword not in title_matches:
                title_matches.append(keyword)
    keyword_points = min(20, len(title_matches) * max(0, title_keyword_points))
    if keyword_points:
        score += keyword_points
        factors.append(f"title keywords={', '.join(title_matches)} (+{keyword_points})")

    if INDUSTRIAL_PRIORITY_CATEGORIES.intersection(classification.categories):
        score += max(0, industrial_bonus)
        factors.append(f"industrial priority (+{max(0, industrial_bonus)})")

    bounded = min(100, max(0, score))
    explanation = f"Score {bounded}/100 based on " + ("; ".join(factors) if factors else "no matching factors") + "."
    return ScoringResult(article, bounded, tuple(factors), explanation)


def score_articles(classifications: list[ClassificationResult], **kwargs: object) -> list[ScoringResult]:
    return [score_article(result, **kwargs) for result in classifications]
