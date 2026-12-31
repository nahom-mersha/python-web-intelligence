from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from web_intelligence import crawler, storage
from web_intelligence.models import Article, normalize_title, normalize_url
from web_intelligence.parsers import parse_spiegel, parse_yahoo_finance


FIXTURES = Path(__file__).with_name("fixtures")
SOURCES = ("spiegel", "yahoo")
NOW = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)


class ParserTests(unittest.TestCase):
    def test_spiegel_fixture_uses_article_link_titles_not_topmarks(self) -> None:
        html = (FIXTURES / "spiegel_homepage.html").read_text(encoding="utf-8")
        articles = parse_spiegel(html, "https://www.spiegel.de")

        self.assertEqual(
            articles,
            [
                Article(
                    "spiegel",
                    "https://www.spiegel.de/politik/deutschland/example-a-12345678-1234-1234-1234-123456789abc",
                    "Achtung, Faschisten!",
                ),
                Article(
                    "spiegel",
                    "https://www.spiegel.de/fitness/example-a-abcdef12-1234-1234-1234-123456789abc",
                    "Fit bleiben",
                ),
            ],
        )
        self.assertNotIn("meinung", [article.title for article in articles])
        self.assertNotIn("Fitness", [article.title for article in articles])

    def test_yahoo_fixture_requires_a_linked_matching_heading(self) -> None:
        html = (FIXTURES / "yahoo_homepage.html").read_text(encoding="utf-8")
        articles = parse_yahoo_finance(html, "https://finance.yahoo.com")
        self.assertEqual(articles, [Article("yahoo", "https://finance.yahoo.com/news/company-results-123.html", "Company results beat expectations")])

    def test_url_and_title_normalization(self) -> None:
        self.assertEqual(normalize_title("  A  spaced\n title "), "A spaced title")
        self.assertEqual(normalize_url("/story/?utm_source=x#part", "https://Example.COM/base"), "https://example.com/story")


class StorageTests(unittest.TestCase):
    def test_legacy_data_migrates_without_discarding_raw_headlines(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.json"
            path.write_text('{"spiegel": ["old headline"], "yahoo": ["old yahoo"]}', encoding="utf-8")

            state = storage.load_storage(path, SOURCES)
            self.assertEqual(state.legacy_headlines["spiegel"], ["old headline"])
            storage.save_storage(path, state)
            reloaded = storage.load_storage(path, SOURCES)

            self.assertEqual(reloaded.legacy_headlines["yahoo"], ["old yahoo"])
            self.assertEqual(reloaded.articles["spiegel"], [])

    def test_history_preserves_old_records_and_deduplicates_url_then_title(self) -> None:
        state = storage.StorageState({"spiegel": [], "yahoo": []}, {"spiegel": [], "yahoo": []})
        first = [Article("spiegel", "https://www.spiegel.de/a-a-12345678-1234-1234-1234-123456789abc", "First title")]
        second = [
            Article("spiegel", "https://www.spiegel.de/a-a-12345678-1234-1234-1234-123456789abc", "First title updated"),
            Article("spiegel", "https://www.spiegel.de/different-a-abcdef12-1234-1234-1234-123456789abc", "First title updated"),
            Article("spiegel", "https://www.spiegel.de/new-a-fedcba12-1234-1234-1234-123456789abc", "Second title"),
        ]
        new_first = storage.update_history(state, {"spiegel": first}, NOW)
        new_second = storage.update_history(state, {"spiegel": second}, NOW + timedelta(hours=1))

        self.assertEqual(len(new_first["spiegel"]), 1)
        self.assertEqual(len(new_second["spiegel"]), 1)
        self.assertEqual(len(state.articles["spiegel"]), 2)
        self.assertEqual(state.articles["spiegel"][0].first_seen_at, NOW.isoformat())
        self.assertEqual(state.articles["spiegel"][0].last_seen_at, (NOW + timedelta(hours=1)).isoformat())

    def test_atomic_round_trip_keeps_history_and_snapshot_separate(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            state = storage.StorageState({"spiegel": [], "yahoo": []}, {"spiegel": [], "yahoo": []})
            storage.update_history(state, {"yahoo": [Article("yahoo", "https://finance.yahoo.com/story", "Markets")]}, NOW)
            storage.save_storage(path, state)
            loaded = storage.load_storage(path, SOURCES)
            self.assertEqual(len(loaded.articles["yahoo"]), 1)
            self.assertEqual(loaded.latest_snapshot["yahoo"], ["https://finance.yahoo.com/story"])


class CrawlerTests(unittest.TestCase):
    def test_rate_limit_uses_retry_after_and_does_not_retry(self) -> None:
        class Response:
            status_code = 429
            headers = {"Retry-After": "120"}
            text = ""

            def raise_for_status(self) -> None:
                raise AssertionError("429 must be handled before raise_for_status")

        with patch("web_intelligence.crawler.requests.get", return_value=Response()) as get:
            with self.assertRaises(crawler.RateLimitError) as context:
                crawler.crawl("yahoo", "https://finance.yahoo.com", now=NOW)

        self.assertEqual(get.call_count, 1)
        self.assertEqual(context.exception.retry_at, NOW + timedelta(minutes=15))

    def test_rate_limited_source_is_skipped_until_saved_cooldown_expires(self) -> None:
        state = storage.StorageState(
            {source: [] for source in crawler.URLS},
            {source: [] for source in crawler.URLS},
            rate_limits={"yahoo": (NOW + timedelta(minutes=20)).isoformat()},
        )
        ready = storage.ready_sources(state, crawler.URLS, NOW)
        self.assertEqual(ready, {source: url for source, url in crawler.URLS.items() if source != "yahoo"})

    def test_one_failed_worker_does_not_hide_successful_articles(self) -> None:
        class Response:
            status_code = 200
            headers: dict[str, str] = {}
            text = '<a href="/story"><h3 class="clamp">Yahoo title</h3></a>'

            def raise_for_status(self) -> None:
                return None

        def fake_get(url: str, **_kwargs):
            if "spiegel" in url:
                raise crawler.requests.ConnectionError("offline")
            return Response()

        with patch("web_intelligence.crawler.requests.get", side_effect=fake_get):
            batch = crawler.get_data()
        self.assertEqual([article.title for article in batch.articles["yahoo"]], ["Yahoo title"])
        self.assertIn("spiegel", batch.failures)


if __name__ == "__main__":
    unittest.main()
