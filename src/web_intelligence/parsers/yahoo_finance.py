"""Yahoo Finance homepage article extraction."""

from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from ..models import Article, normalize_title, normalize_url
from . import unique_articles


def parse_yahoo_finance(html: str, base_url: str) -> list[Article]:
    """Extract Yahoo headline elements only when they link to an article URL."""
    soup = BeautifulSoup(html, "html.parser")
    articles: list[Article] = []
    for heading in soup.find_all("h3", class_="clamp"):
        link = heading.find_parent("a", href=True)
        if link is None:
            continue
        url = normalize_url(link["href"], base_url)
        title = normalize_title(heading.get_text(" ", strip=True))
        if title and urlsplit(url).scheme in {"http", "https"}:
            articles.append(Article(source="yahoo", url=url, title=title))
    return unique_articles(articles)
