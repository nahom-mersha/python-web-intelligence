"""Explainable, title-and-URL based news-content filtering."""

from __future__ import annotations

from dataclasses import dataclass
import re
from collections.abc import Iterable, Mapping

from .models import ArticleRecord


DEFAULT_TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "artificial_intelligence": ("artificial intelligence", "künstliche intelligenz", " ai ", "ki", "machine learning", "maschinelles lernen", "deep learning", "generative ai", "generative ki", "llm", "chatbot"),
    "industrial_automation": ("industrial automation", "automation", "automatisierung", "automatisiert", "industrie 4.0", "control system", "steuerungstechnik", "leittechnik", "plc", "speicherprogrammierbare steuerung", "scada", "digital twin", "digitaler zwilling"),
    "robotics": ("robot", "robotics", "robotik", "roboter", "cobot", "kollaborativer roboter", "autonomous system", "autonomes system"),
    "manufacturing": ("manufacturing", "fertigung", "produktion", "factory", "fabrik", "produktionslinie", "production line", "industrial plant", "industrieanlage", "smart factory", "industrielle produktion"),
    "energy_technology": ("energy storage", "energiespeicher", "battery technology", "batterietechnik", "hydrogen", "wasserstoff", "renewable energy", "erneuerbare energie", "power grid", "stromnetz", "wind turbine", "windkraftanlage", "solar power", "solarenergie", "elektrifizierung", "elektrotechnik"),
    "engineering_and_industrial_software": ("engineering software", "industrielle software", "industrial software", "software", "simulation", "cad", "digital engineering", "digitalisierung", "digitalisation", "industrial internet", "industrie-software"),
}

# Additional German industry terminology kept in the shared filtering/classification dictionary.
DEFAULT_TOPIC_KEYWORDS["artificial_intelligence"] += ("künstliche intelligenz", "neuronales netz", "neuronale netze")
DEFAULT_TOPIC_KEYWORDS["industrial_automation"] += ("industrielle automatisierung", "prozessautomatisierung", "fertigungsautomatisierung", "sps")
DEFAULT_TOPIC_KEYWORDS["robotics"] += ("industrieroboter", "serviceroboter", "autonome roboter", "kollaborative roboter")
DEFAULT_TOPIC_KEYWORDS["manufacturing"] += ("industrielle fertigung", "produktionsanlage", "fertigungsanlage")
DEFAULT_TOPIC_KEYWORDS["energy_technology"] += ("batterietechnologie", "wasserstofftechnologie", "erneuerbare energien", "windenergie", "brennstoffzelle")
DEFAULT_TOPIC_KEYWORDS["engineering_and_industrial_software"] += ("ingenieursoftware", "konstruktionssoftware", "digitale konstruktion")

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
    matched_terms: tuple[str, ...] = ()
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

    matched_by_topic = {
        topic: tuple(str(keyword).strip() for keyword in keywords if _contains_term(title_url, str(keyword).casefold().strip()))
        for topic, keywords in topic_keywords.items()
    }
    matched = tuple(topic for topic, terms in matched_by_topic.items() if terms)
    matched_terms = tuple(term for terms in matched_by_topic.values() for term in terms)
    if matched:
        return FilterResult(article, True, matched_topics=matched, matched_terms=matched_terms)
    return FilterResult(article, False, exclusion_reason="no configured topic match")


def filter_articles(articles: Iterable[ArticleRecord], **kwargs: object) -> list[FilterResult]:
    """Evaluate every record; no records are removed from storage by filtering."""
    return [evaluate_article(article, **kwargs) for article in articles]  # type: ignore[arg-type]
