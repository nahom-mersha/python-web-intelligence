"""Optional Groq summaries with conservative article-content validation."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
import logging

import requests
from bs4 import BeautifulSoup

from .config import REQUEST_TIMEOUT, USER_AGENT, get_groq_api_key, get_groq_model
from .models import ArticleRecord

LOGGER = logging.getLogger(__name__)
MIN_ARTICLE_CHARS = 200
MIN_ARTICLE_PARAGRAPHS = 2
ACCESS_MARKERS = (
    "subscribe to continue", "subscription required", "subscriber-only", "paywall",
    "access denied", "you don't have access", "403 forbidden", "please log in",
    "sign in to read", "this article is no longer available", "article has expired",
    "enable javascript", "verify you are human", "checking your browser",
    "der artikel ist nicht mehr abrufbar", "älter als 30 tage",
    "bereits zehnmal geöffnet", "artikel nicht mehr verfügbar", "nicht mehr verfügbar",
)
BOILERPLATE_MARKERS = ("accept cookies", "cookie settings", "privacy policy", "all rights reserved")


@dataclass(frozen=True)
class ExtractionResult:
    text: str
    success: bool
    error: str | None = None


@dataclass(frozen=True)
class SummaryResult:
    article_url: str
    summary: str | None
    model: str
    success: bool
    error: str | None = None


def _contains_access_marker(text: str) -> bool:
    """Return whether normalized text contains a known access/subscription marker."""
    lowered = " ".join(text.casefold().split())
    return any(marker in lowered for marker in ACCESS_MARKERS)


def _meaningful_paragraphs(container: object) -> list[str]:
    paragraphs = []
    for paragraph in container.find_all("p"):
        text = " ".join(paragraph.get_text(" ", strip=True).split())
        if len(text) >= 40 and text.casefold() not in BOILERPLATE_MARKERS:
            paragraphs.append(text)
    return paragraphs


def extract_article_content(url: str, fetch: Callable[..., object] = requests.get) -> ExtractionResult:
    if not isinstance(url, str) or not url.strip():
        return ExtractionResult("", False, "malformed article URL")
    try:
        response = fetch(url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        page_text = soup.get_text(" ", strip=True)
        if _contains_access_marker(page_text):
            return ExtractionResult("", False, "access, subscription, or bot-protection page detected")
        for unwanted in soup.select("script, style, nav, footer, aside, form, header, .advertisement, .related, .newsletter, .cookie-banner"):
            unwanted.decompose()
        containers = soup.select("[itemprop='articleBody'], article, .article-body, .article-content, .article__body, main")
        candidates = [_meaningful_paragraphs(container) for container in containers]
        candidates.append(_meaningful_paragraphs(soup))
        paragraphs = max(candidates, key=lambda items: sum(map(len, items)), default=[])
        text = "\n".join(paragraphs)
        if len(paragraphs) < MIN_ARTICLE_PARAGRAPHS or len(text) < MIN_ARTICLE_CHARS:
            return ExtractionResult("", False, "insufficient meaningful article text")
        return ExtractionResult(text, True)
    except (requests.RequestException, AttributeError, TypeError) as exc:
        return ExtractionResult("", False, "article fetch or parsing failed")


def extract_article_text(url: str, fetch: Callable[..., object] = requests.get) -> str:
    """Backward-compatible text helper; invalid content returns an empty string."""
    return extract_article_content(url, fetch).text


def _validate_content(text: object) -> ExtractionResult:
    if not isinstance(text, str) or len(text.strip()) < MIN_ARTICLE_CHARS:
        return ExtractionResult("", False, "insufficient meaningful article text")
    lowered = " ".join(text.casefold().split())
    if _contains_access_marker(text) or any(marker in lowered for marker in BOILERPLATE_MARKERS):
        return ExtractionResult("", False, "access, subscription, or boilerplate content detected")
    return ExtractionResult(text.strip(), True)


def summarize_article(article: ArticleRecord, model: str | None = None, api_key: str | None = None, content: str | None = None, client: object | None = None) -> SummaryResult:
    selected_model = model or get_groq_model()
    if not isinstance(article, ArticleRecord) or not isinstance(article.url, str) or not article.url.strip():
        return SummaryResult("", None, selected_model, False, "malformed article record")
    key = api_key if api_key is not None else get_groq_api_key()
    if not key:
        return SummaryResult(article.url, None, selected_model, False, "GROQ_API_KEY is not configured")
    extraction = _validate_content(content) if content is not None else extract_article_content(article.url)
    if not extraction.success:
        return SummaryResult(article.url, None, selected_model, False, extraction.error)
    try:
        if client is None:
            from groq import Groq
            client = Groq(api_key=key)
        response = client.chat.completions.create(model=selected_model, messages=[
            {"role": "system", "content": "Summarize the supplied article in English in 2 to 4 concise sentences, regardless of the article's original language. Use only the supplied article content; do not invent facts. Preserve important names, dates, figures, and technical details."},
            {"role": "user", "content": extraction.text[:12000]},
        ], temperature=0.2)
        summary = response.choices[0].message.content.strip()
        if not summary:
            return SummaryResult(article.url, None, selected_model, False, "Groq returned an empty summary")
        return SummaryResult(article.url, summary, selected_model, True)
    except Exception:
        LOGGER.warning("summary_failed url=%s", article.url)
        return SummaryResult(article.url, None, selected_model, False, "Groq summarization failed")


def summarize_scored_articles(scored_articles: Iterable[object]) -> list[SummaryResult]:
    ordered = sorted(scored_articles, key=lambda item: getattr(item, "score", 0), reverse=True)
    return [summarize_article(item.article) for item in ordered if hasattr(item, "article")]
