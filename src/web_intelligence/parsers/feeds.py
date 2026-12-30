"""Small RSS and Atom parsers for publisher-provided article feeds."""

from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from ..models import Article, normalize_title, normalize_url
from . import unique_articles


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].casefold()


def _child(element: ET.Element, name: str) -> ET.Element | None:
    return next((child for child in element if _local_name(child.tag) == name), None)


def _text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return normalize_title(" ".join(element.itertext()))


def _rss_link(element: ET.Element) -> str:
    link = _child(element, "link")
    if link is None:
        return ""
    return link.attrib.get("href", "").strip() or _text(link)


def _atom_link(element: ET.Element) -> str:
    for link in element:
        if _local_name(link.tag) != "link":
            continue
        relation = link.attrib.get("rel", "alternate").casefold()
        if relation == "alternate" and link.attrib.get("href", "").strip():
            return link.attrib["href"].strip()
    return ""


def _articles(entries: Iterable[ET.Element], base_url: str, source: str, atom: bool) -> list[Article]:
    articles = []
    for entry in entries:
        title = _text(_child(entry, "title"))
        raw_url = _atom_link(entry) if atom else _rss_link(entry)
        if not title or not raw_url:
            continue
        try:
            url = normalize_url(raw_url, base_url)
            parts = urlsplit(url)
        except ValueError:
            continue
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            continue
        articles.append(Article(source=source, url=url, title=title))
    return unique_articles(articles)


def parse_feed(response_text: str, base_url: str, source: str) -> list[Article]:
    """Parse an RSS 2.0 or Atom feed using the existing Article contract."""
    if not isinstance(response_text, str):
        raise TypeError("Feed response must be text.")
    if not response_text.strip():
        return []
    try:
        root = ET.fromstring(response_text)
    except ET.ParseError as exc:
        raise ValueError("Malformed RSS or Atom XML.") from exc

    root_name = _local_name(root.tag)
    if root_name == "rss":
        channel = _child(root, "channel")
        if channel is None:
            raise ValueError("RSS feed is missing its channel element.")
        return _articles((item for item in channel if _local_name(item.tag) == "item"), base_url, source, atom=False)
    if root_name == "feed":
        return _articles((entry for entry in root if _local_name(entry.tag) == "entry"), base_url, source, atom=True)
    raise ValueError(f"Unsupported feed root element: {root_name or 'empty'}.")


def parse_robot_report(response_text: str, base_url: str) -> list[Article]:
    return parse_feed(response_text, base_url, "robot_report")


def parse_automation_world(response_text: str, base_url: str) -> list[Article]:
    return parse_feed(response_text, base_url, "automation_world")


def parse_industryweek(response_text: str, base_url: str) -> list[Article]:
    return parse_feed(response_text, base_url, "industryweek")
