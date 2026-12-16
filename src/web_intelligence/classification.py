"""Deterministic, explainable multi-label article classification."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import re

from .filtering import DEFAULT_TOPIC_KEYWORDS
from .models import ArticleRecord

CATEGORY_NAMES: dict[str, str] = {
    "artificial_intelligence": "Artificial Intelligence",
    "industrial_automation": "Industrial Automation",
    "robotics": "Robotics",
    "manufacturing": "Manufacturing",
    "energy_technology": "Energy Technology",
    "engineering_and_industrial_software": "Engineering Software",
}


@dataclass(frozen=True)
class ClassificationResult:
    article: ArticleRecord
    categories: tuple[str, ...] = ()
    matched_keywords: dict[str, tuple[str, ...]] | None = None
    error: str | None = None


def _matches(text: str, keyword: str) -> bool:
    keyword = keyword.casefold().strip()
    if not keyword:
        return False
    if keyword.isalpha() and " " not in keyword:
        return bool(re.search(rf"\b{re.escape(keyword)}\b", text))
    return keyword in text


def classify_article(article: ArticleRecord, topic_keywords: Mapping[str, Iterable[str]] = DEFAULT_TOPIC_KEYWORDS) -> ClassificationResult:
    if not isinstance(article, ArticleRecord):
        return ClassificationResult(article, error="malformed article record")
    if not isinstance(article.title, str) or not article.title.strip() or not isinstance(article.url, str) or not article.url.strip():
        return ClassificationResult(article, error="missing title or URL")
    text = f"{article.title} {article.url}".casefold()
    categories: list[str] = []
    evidence: dict[str, tuple[str, ...]] = {}
    for rule_name, keywords in topic_keywords.items():
        matched = tuple(str(keyword).strip() for keyword in keywords if _matches(text, str(keyword)))
        category = CATEGORY_NAMES.get(rule_name, rule_name)
        if matched:
            categories.append(category)
            evidence[category] = matched
    return ClassificationResult(article, tuple(categories), evidence)


def classify_articles(articles: Iterable[ArticleRecord], **kwargs: object) -> list[ClassificationResult]:
    return [classify_article(article, **kwargs) for article in articles]  # type: ignore[arg-type]
