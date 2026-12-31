from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from web_intelligence import crawler
from web_intelligence.classification import classify_articles
from web_intelligence.config import SOURCE_URLS
from web_intelligence.database import connect, initialize, persist_intelligence
from web_intelligence.models import ArticleRecord
from web_intelligence.parsers import PARSERS, parse_automation_world, parse_industryweek, parse_robot_report
from web_intelligence.scoring import score_articles


RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel>
  <item><title>  Robotics   launches a new system </title>
    <link>https://www.therobotreport.com/robotics/new-system/?utm_source=feed#top</link>
    <pubDate>Tue, 29 Dec 2026 10:00:00 GMT</pubDate><description>Summary text.</description>
  </item>
  <item><title>Industrial automation update</title><link>../automation/update</link></item>
</channel></rss>"""

ATOM = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Automation World</title>
  <entry><title>Robotics and automation integration</title>
    <link rel="alternate" href="/news/robotics-integration?utm_campaign=feed#article"/>
    <updated>2026-12-29T10:00:00Z</updated><summary>Useful summary.</summary>
  </entry>
  <entry><title>Link selection test</title>
    <link rel="self" href="/feed/self.xml"/>
    <link href="/news/default-alternate"/>
  </entry>
</feed>"""


def test_rss_parsing_extracts_multiple_entries_and_normalizes_links():
    articles = parse_robot_report(RSS, "https://www.therobotreport.com/feed/")
    assert [(article.source, article.title, article.url) for article in articles] == [
        (
            "robot_report",
            "Robotics launches a new system",
            "https://www.therobotreport.com/robotics/new-system",
        ),
        (
            "robot_report",
            "Industrial automation update",
            "https://www.therobotreport.com/automation/update",
        ),
    ]


def test_atom_parsing_supports_namespaces_and_alternate_links():
    articles = parse_automation_world(ATOM, "https://www.automationworld.com/feed.xml")
    assert [(article.source, article.title, article.url) for article in articles] == [
        (
            "automation_world",
            "Robotics and automation integration",
            "https://www.automationworld.com/news/robotics-integration",
        ),
        (
            "automation_world",
            "Link selection test",
            "https://www.automationworld.com/news/default-alternate",
        ),
    ]


@pytest.mark.parametrize(
    ("parser", "source"),
    (
        (parse_robot_report, "robot_report"),
        (parse_automation_world, "automation_world"),
        (parse_industryweek, "industryweek"),
    ),
)
def test_source_parser_wrappers_keep_stable_identifiers(parser, source):
    article = parser(RSS, "https://example.test/feed/")[0]
    assert article.source == source


def test_entries_missing_title_or_link_and_unusable_links_are_skipped():
    xml = """<rss version="2.0"><channel>
      <item><title>Missing link</title></item>
      <item><link>/missing-title</link></item>
      <item><title>Unusable link</title><link>javascript:alert(1)</link></item>
      <item><title>Valid title</title><link>/valid</link></item>
    </channel></rss>"""
    articles = parse_industryweek(xml, "https://www.industryweek.com/feed/")
    assert [(article.title, article.url) for article in articles] == [
        ("Valid title", "https://www.industryweek.com/valid")
    ]


def test_empty_feed_returns_no_articles_and_malformed_xml_raises_clear_error():
    assert parse_robot_report("", "https://www.therobotreport.com/feed/") == []
    assert parse_robot_report("<rss version='2.0'><channel/></rss>", "https://www.therobotreport.com/feed/") == []
    with pytest.raises(ValueError, match="Malformed RSS or Atom XML"):
        parse_robot_report("<rss><channel><item>", "https://www.therobotreport.com/feed/")


def test_duplicate_normalized_urls_and_titles_are_removed():
    xml = """<rss version="2.0"><channel>
      <item><title>Robot launch</title><link>https://example.test/a?utm_source=x</link></item>
      <item><title>Different title</title><link>https://example.test/a?ref=feed</link></item>
      <item><title>  ROBOT   LAUNCH </title><link>https://example.test/b</link></item>
      <item><title>Another launch</title><link>https://example.test/c</link></item>
    </channel></rss>"""
    articles = parse_robot_report(xml, "https://www.therobotreport.com/feed/")
    assert [(article.title, article.url) for article in articles] == [
        ("Robot launch", "https://example.test/a"),
        ("Another launch", "https://example.test/c"),
    ]


def test_new_source_urls_and_parser_registry_are_connected():
    expected_urls = {
        "robot_report": "https://www.therobotreport.com/feed/",
        "automation_world": "https://www.automationworld.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D",
        "industryweek": "https://www.industryweek.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D",
    }
    assert SOURCE_URLS["spiegel"] == "https://www.spiegel.de"
    assert SOURCE_URLS["yahoo"] == "https://finance.yahoo.com"
    for source, url in expected_urls.items():
        assert SOURCE_URLS[source] == url
        assert source in PARSERS


def test_crawler_routes_feed_sources_and_keeps_other_sources_running():
    class Response:
        def __init__(self, text="", status_code=200, headers=None):
            self.text = text
            self.status_code = status_code
            self.headers = headers or {}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise crawler.requests.HTTPError(f"HTTP {self.status_code}")

    urls = {
        "robot_report": SOURCE_URLS["robot_report"],
        "automation_world": SOURCE_URLS["automation_world"],
        "industryweek": SOURCE_URLS["industryweek"],
    }

    def fake_get(url, **_kwargs):
        if url == urls["robot_report"]:
            return Response(RSS)
        if url == urls["automation_world"]:
            return Response(ATOM)
        return Response(status_code=429, headers={"Retry-After": "120"})

    with patch("web_intelligence.crawler.requests.get", side_effect=fake_get) as get:
        batch = crawler.get_data(urls)

    assert [article.source for article in batch.articles["robot_report"]] == ["robot_report", "robot_report"]
    assert [article.source for article in batch.articles["automation_world"]] == ["automation_world", "automation_world"]
    assert "industryweek" in batch.failures
    assert "industryweek" in batch.rate_limits
    assert get.call_count == 3
    for call in get.call_args_list:
        assert call.kwargs["timeout"] == crawler.REQUEST_TIMEOUT
        assert call.kwargs["headers"] == crawler.HEADERS


def test_malformed_feed_is_reported_without_hiding_successful_feed():
    class Response:
        status_code = 200
        headers = {}

        def __init__(self, text):
            self.text = text

        def raise_for_status(self):
            return None

    urls = {
        "robot_report": SOURCE_URLS["robot_report"],
        "industryweek": SOURCE_URLS["industryweek"],
    }
    with patch(
        "web_intelligence.crawler.requests.get",
        side_effect=lambda url, **_kwargs: Response(RSS if url == urls["robot_report"] else "<feed>"),
    ):
        batch = crawler.get_data(urls)
    assert batch.articles["robot_report"]
    assert "industryweek" in batch.failures
    assert "Parsing failed" in batch.failures["industryweek"]


def test_articles_from_new_sources_classify_score_and_persist_separately(tmp_path):
    parsed = [
        parse_robot_report(
            "<rss><channel><item><title>Robotics factory launches automation</title><link>https://www.therobotreport.com/robotics/factory</link></item></channel></rss>",
            SOURCE_URLS["robot_report"],
        )[0],
        parse_automation_world(
            "<feed xmlns='http://www.w3.org/2005/Atom'><entry><title>Industrial automation update</title><link href='https://www.automationworld.com/news/automation'/></entry></feed>",
            SOURCE_URLS["automation_world"],
        )[0],
        parse_industryweek(
            "<rss><channel><item><title>Manufacturing robotics investment</title><link>https://www.industryweek.com/technology/robotics</link></item></channel></rss>",
            SOURCE_URLS["industryweek"],
        )[0],
    ]
    now = datetime.now(timezone.utc).isoformat()
    records = [ArticleRecord(article.source, article.url, article.title, now, now) for article in parsed]
    classifications = classify_articles(records)
    scores = score_articles(classifications)
    path = tmp_path / "new-sources.db"
    with connect(path) as db:
        initialize(db)
    persist_intelligence(classifications, scores, [], path, articles=records)
    with connect(path) as db:
        rows = db.execute(
            "SELECT a.source,a.url,c.category,s.score FROM articles AS a LEFT JOIN article_classifications AS c ON c.article_id=a.article_id LEFT JOIN article_scores AS s ON s.article_id=a.article_id ORDER BY a.source"
        ).fetchall()

    assert {row["source"] for row in rows} == {"robot_report", "automation_world", "industryweek"}
    assert all(row["score"] is not None for row in rows)
