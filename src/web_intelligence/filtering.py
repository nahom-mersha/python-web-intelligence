"""Explainable, title-and-URL based news-content filtering."""

from __future__ import annotations

from dataclasses import dataclass
import re
from collections.abc import Iterable, Mapping

from .models import ArticleRecord


DEFAULT_TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "artificial_intelligence": ("artificial intelligence", " ai ", "machine learning", "deep learning", "generative ai", "llm"),
    "industrial_automation": ("industrial automation", "automation", "control system", "plc", "scada", "digital twin"),
    "robotics": ("robot", "robotics", "cobot", "autonomous system"),
    "manufacturing": ("manufacturing", "factory", "production line", "industrial plant", "smart factory"),
    "energy_technology": ("energy storage", "battery technology", "hydrogen", "renewable energy", "power grid", "wind turbine", "solar power"),
    "engineering_and_industrial_software": ("engineering software", "industrial software", "simulation", "cad", "digital engineering", "industrial internet"),
}

DEFAULT_EXCLUSION_TERMS: tuple[str, ...] = (
    "recipe", "recipes", "horoscope", "astrology", "crossword", "sudoku", "wordle",
    "games", "game", "shopping", "deal", "discount", "coupon", "celebrity", "reality tv",
)

DEFAULT_EXCLUSION_URL_PATTERNS: tuple[str, ...] = (
    r"/(recipe|recipes|games?|horoscope|astrology|shopping)(/|$)",
)


@dataclass(frozen=True)
class FilterResult:
    article: ArticleRecord
    relevant: bool
    matched_topics: tuple[str, ...] = ()
    exclusion_reason: str | None = None


def _contains_term(text: str, term: str) -> bool:
    if term.isalpha() and " " not in term:
        return bool(re.search(rf"\b{re.escape(term)}\b", text))
    return term in text


def evaluate_article(
    article: ArticleRecord,
    topic_keywords: Mapping[str, Iterable[str]] = DEFAULT_TOPIC_KEYWORDS,
    exclusion_terms: Iterable[str] = DEFAULT_EXCLUSION_TERMS,
    exclusion_url_patterns: Iterable[str] = DEFAULT_EXCLUSION_URL_PATTERNS,
) -> FilterResult:
    """Classify one record using deterministic, explainable rules."""
    if not isinstance(article, ArticleRecord):
        return FilterResult(article, False, exclusion_reason="malformed article record")
    if not isinstance(article.title, str) or not article.title.strip() or not isinstance(article.url, str) or not article.url.strip():
        return FilterResult(article, False, exclusion_reason="missing title or URL")

    title_url = f"{article.title} {article.url}".casefold()
    for pattern in exclusion_url_patterns:
        if re.search(pattern, article.url, re.IGNORECASE):
            return FilterResult(article, False, exclusion_reason=f"excluded URL pattern: {pattern}")
    for term in exclusion_terms:
        normalized_term = str(term).casefold().strip()
        if normalized_term and _contains_term(title_url, normalized_term):
            return FilterResult(article, False, exclusion_reason=f"excluded term: {normalized_term}")

    matched = tuple(
        topic for topic, keywords in topic_keywords.items()
        if any(_contains_term(title_url, str(keyword).casefold().strip()) for keyword in keywords)
    )
    if matched:
        return FilterResult(article, True, matched_topics=matched)
    return FilterResult(article, False, exclusion_reason="no configured topic match")


def filter_articles(articles: Iterable[ArticleRecord], **kwargs: object) -> list[FilterResult]:
    """Evaluate every record; no records are removed from storage by filtering."""
    return [evaluate_article(article, **kwargs) for article in articles]  # type: ignore[arg-type]
