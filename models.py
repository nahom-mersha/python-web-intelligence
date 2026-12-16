"""Small, dependency-free models and normalization helpers for articles."""

from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import urljoin, urlsplit, urlunsplit


SPIEGEL_ARTICLE_PATH = re.compile(r"-a-[0-9a-f]{8}-[0-9a-f-]{27,}$", re.IGNORECASE)


def normalize_title(title: str) -> str:
    """Collapse page whitespace while preserving the display title's casing."""
    return " ".join(title.split())


def title_key(title: str) -> str:
    return normalize_title(title).casefold()


def normalize_url(url: str, base_url: str | None = None) -> str:
    """Resolve relative URLs and remove fragments/tracking query parameters."""
    resolved = urljoin(base_url or "", url)
    parts = urlsplit(resolved)
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, "", ""))


def is_spiegel_article_url(url: str) -> bool:
    parts = urlsplit(url)
    return parts.netloc.lower() in {"spiegel.de", "www.spiegel.de"} and bool(
        SPIEGEL_ARTICLE_PATH.search(parts.path)
    )


@dataclass(frozen=True)
class Article:
    source: str
    url: str
    title: str


@dataclass(frozen=True)
class ArticleRecord:
    source: str
    url: str
    title: str
    first_seen_at: str
    last_seen_at: str

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "ArticleRecord":
        required = ("source", "url", "title", "first_seen_at", "last_seen_at")
        if not all(isinstance(data.get(field), str) and data[field] for field in required):
            raise ValueError("Article records require non-empty string fields.")
        return cls(**{field: data[field] for field in required})  # type: ignore[arg-type]

    def to_dict(self) -> dict[str, str]:
        return {
            "source": self.source,
            "url": self.url,
            "title": self.title,
            "first_seen_at": self.first_seen_at,
            "last_seen_at": self.last_seen_at,
        }
