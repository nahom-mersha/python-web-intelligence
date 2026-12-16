"""Source-specific article parsers and their shared registry."""

from collections.abc import Callable

from ..models import Article, title_key


def unique_articles(articles: list[Article]) -> list[Article]:
    """Keep the first article for each URL and normalized title."""
    unique: list[Article] = []
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    for article in articles:
        if article.url in seen_urls or title_key(article.title) in seen_titles:
            continue
        unique.append(article)
        seen_urls.add(article.url)
        seen_titles.add(title_key(article.title))
    return unique


from .spiegel import parse_spiegel
from .yahoo_finance import parse_yahoo_finance


PARSERS: dict[str, Callable[[str, str], list[Article]]] = {
    "yahoo": parse_yahoo_finance,
    "spiegel": parse_spiegel,
    "yahoo_finance": parse_yahoo_finance,
}

__all__ = ["PARSERS", "parse_spiegel", "parse_yahoo_finance"]
