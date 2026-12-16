"""Website-specific extraction of linked article headlines."""

from collections.abc import Callable
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from models import Article, is_spiegel_article_url, normalize_title, normalize_url, title_key


def _unique_articles(articles: list[Article]) -> list[Article]:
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


def parse_spiegel(html: str, base_url: str) -> list[Article]:
    """Extract verified SPIEGEL article links, not their ``topmark`` kickers."""
    soup = BeautifulSoup(html, "html.parser")
    articles: list[Article] = []
    for link in soup.select("a[href][title]"):
        url = normalize_url(link["href"], base_url)
        title = normalize_title(link["title"])
        if title and is_spiegel_article_url(url):
            articles.append(Article(source="spiegel", url=url, title=title))
    return _unique_articles(articles)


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
    return _unique_articles(articles)


PARSERS: dict[str, Callable[[str, str], list[Article]]] = {
    "yahoo": parse_yahoo_finance,
    "spiegel": parse_spiegel,
    "yahoo_finance": parse_yahoo_finance,
}
