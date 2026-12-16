"""SPIEGEL homepage article extraction."""

from bs4 import BeautifulSoup

from ..models import Article, is_spiegel_article_url, normalize_title, normalize_url
from . import unique_articles


def parse_spiegel(html: str, base_url: str) -> list[Article]:
    """Extract verified SPIEGEL article links, not their ``topmark`` kickers."""
    soup = BeautifulSoup(html, "html.parser")
    articles: list[Article] = []
    for link in soup.select("a[href][title]"):
        url = normalize_url(link["href"], base_url)
        title = normalize_title(link["title"])
        if title and is_spiegel_article_url(url):
            articles.append(Article(source="spiegel", url=url, title=title))
    return unique_articles(articles)
