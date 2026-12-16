"""Optional Groq-powered summaries for relevant article records."""
from __future__ import annotations
from collections.abc import Callable, Iterable
from dataclasses import dataclass
import logging
import requests
from bs4 import BeautifulSoup
from .config import REQUEST_TIMEOUT, USER_AGENT, get_groq_api_key, get_groq_model
from .models import ArticleRecord
LOGGER = logging.getLogger(__name__)
@dataclass(frozen=True)
class SummaryResult:
    article_url: str
    summary: str | None
    model: str
    success: bool
    error: str | None = None
def extract_article_text(url: str, fetch: Callable[..., object] = requests.get) -> str:
    if not isinstance(url, str) or not url.strip(): return ""
    try:
        response = fetch(url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        for unwanted in soup.select("script, style, nav, footer, aside, form"): unwanted.decompose()
        return "\n".join(text for text in (" ".join(p.get_text(" ", strip=True).split()) for p in soup.find_all("p")) if text)
    except (requests.RequestException, AttributeError, TypeError): return ""
def summarize_article(article: ArticleRecord, model: str | None = None, api_key: str | None = None, content: str | None = None, client: object | None = None) -> SummaryResult:
    selected_model = model or get_groq_model()
    if not isinstance(article, ArticleRecord) or not isinstance(article.url, str) or not article.url.strip():
        return SummaryResult("", None, selected_model, False, "malformed article record")
    key = api_key if api_key is not None else get_groq_api_key()
    if not key: return SummaryResult(article.url, None, selected_model, False, "GROQ_API_KEY is not configured")
    body = content if content is not None else extract_article_text(article.url)
    if not isinstance(body, str) or not body.strip(): return SummaryResult(article.url, None, selected_model, False, "article body is empty or unavailable")
    try:
        if client is None:
            from groq import Groq
            client = Groq(api_key=key)
        response = client.chat.completions.create(model=selected_model, messages=[
            {"role": "system", "content": "Summarize the supplied article in 2 to 4 concise sentences. Use only the supplied text; do not invent facts."},
            {"role": "user", "content": body[:12000]},
        ], temperature=0.2)
        summary = response.choices[0].message.content.strip()
        if not summary: return SummaryResult(article.url, None, selected_model, False, "Groq returned an empty summary")
        return SummaryResult(article.url, summary, selected_model, True)
    except Exception:
        LOGGER.warning("summary_failed url=%s", article.url)
        return SummaryResult(article.url, None, selected_model, False, "Groq summarization failed")
def summarize_scored_articles(scored_articles: Iterable[object]) -> list[SummaryResult]:
    ordered = sorted(scored_articles, key=lambda item: getattr(item, "score", 0), reverse=True)
    return [summarize_article(item.article) for item in ordered if hasattr(item, "article")]
