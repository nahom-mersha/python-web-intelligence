"""Concurrent HTTP crawling with deliberate, conservative rate-limit handling."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import logging
from collections.abc import Mapping

import requests

from models import Article
from parser import PARSERS


LOGGER = logging.getLogger(__name__)
URLS = {"spiegel": "https://www.spiegel.de", "yahoo": "https://finance.yahoo.com"}
HEADERS = {"User-Agent": "PythonWebIntelligence/1.0 (+educational project)"}
REQUEST_TIMEOUT = (5, 20)
MINIMUM_RATE_LIMIT_COOLDOWN = timedelta(minutes=15)


class CrawlError(RuntimeError):
    """A source could not be fetched or parsed."""


class RateLimitError(CrawlError):
    def __init__(self, retry_at: datetime) -> None:
        self.retry_at = retry_at
        super().__init__(f"HTTP 429; cooldown until {retry_at.isoformat()}")


@dataclass(frozen=True)
class CrawlBatch:
    articles: dict[str, list[Article]]
    failures: dict[str, str]
    rate_limits: dict[str, str]


def _rate_limit_until(retry_after: str | None, now: datetime) -> datetime:
    fallback = now + MINIMUM_RATE_LIMIT_COOLDOWN
    if not retry_after:
        return fallback
    try:
        return max(fallback, now + timedelta(seconds=max(0, int(retry_after))))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(retry_after)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            return max(fallback, retry_at.astimezone(timezone.utc))
        except (TypeError, ValueError, IndexError):
            return fallback


def crawl(source_name: str, url: str, now: datetime | None = None) -> list[Article]:
    parser = PARSERS.get(source_name)
    if parser is None:
        raise CrawlError(f"No parser is configured for source '{source_name}'.")
    try:
        response = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        if response.status_code == 429:
            current_time = now or datetime.now(timezone.utc)
            raise RateLimitError(_rate_limit_until(response.headers.get("Retry-After"), current_time))
        response.raise_for_status()
    except RateLimitError:
        raise
    except requests.RequestException as exc:
        raise CrawlError(f"HTTP request failed: {exc}") from exc

    try:
        articles = parser(response.text, url)
    except Exception as exc:
        raise CrawlError(f"Parsing failed: {exc}") from exc
    LOGGER.info("source=%s extracted_articles=%d", source_name, len(articles))
    return articles


def get_data(urls: Mapping[str, str] | None = None) -> CrawlBatch:
    sources = dict(urls or URLS)
    articles: dict[str, list[Article]] = {}
    failures: dict[str, str] = {}
    rate_limits: dict[str, str] = {}
    if not sources:
        return CrawlBatch(articles, failures, rate_limits)

    with ThreadPoolExecutor(max_workers=len(sources), thread_name_prefix="crawler") as executor:
        futures = {executor.submit(crawl, source, url): source for source, url in sources.items()}
        for future in as_completed(futures):
            source = futures[future]
            try:
                articles[source] = future.result()
            except RateLimitError as exc:
                rate_limits[source] = exc.retry_at.isoformat()
                failures[source] = str(exc)
                LOGGER.warning("source=%s rate_limited retry_at=%s", source, exc.retry_at.isoformat())
            except CrawlError as exc:
                failures[source] = str(exc)
                LOGGER.error("source=%s crawl_failed=%s", source, exc)
            except Exception:
                failures[source] = "Unexpected crawler worker error"
                LOGGER.exception("source=%s unexpected_crawl_failure", source)
    return CrawlBatch(articles, failures, rate_limits)
