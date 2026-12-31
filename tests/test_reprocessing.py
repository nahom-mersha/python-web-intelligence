from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import Mock, patch
import unittest

from web_intelligence import cli, storage
from web_intelligence.models import ArticleRecord

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc).isoformat()


def record(url: str, title: str) -> ArticleRecord:
    return ArticleRecord("spiegel", url, title, NOW, NOW)


class ReprocessingTests(unittest.TestCase):
    def test_new_article_limit_zero_one_five_and_above_count(self) -> None:
        records = [record(f"https://example.test/limit-{i}", f"Robotics automation factory {i}") for i in range(3)]
        for limit, expected in ((0, 0), (1, 1), (5, 3), (10, 3)):
            with self.subTest(limit=limit), patch("web_intelligence.cli.summarize_scored_articles", return_value=[]) as summarize, patch("web_intelligence.cli.persist_intelligence"):
                _, scored, _ = cli.process_records(records, new_article_summary_limit=limit)
            self.assertEqual(len(scored), 3)
            self.assertEqual(len(summarize.call_args.args[0]), expected)

    def test_normal_processing_uses_only_new_records(self) -> None:
        existing = record("https://example.test/old", "Old robotics article")
        new = record("https://example.test/new", "New robotics article")
        with patch("web_intelligence.cli.summarize_scored_articles", return_value=[]) as summarize:
            filtered, scored, _ = cli.process_records([new], summary_limit=None)
        self.assertEqual(len(scored), 1)
        self.assertNotIn(existing.title, filtered["spiegel"])
        summarize.assert_called_once()

    def test_reprocessing_uses_historical_records_and_limit(self) -> None:
        records = [record(f"https://example.test/{i}", f"Robotics factory {i}") for i in range(7)]
        with patch("web_intelligence.cli.summarize_scored_articles", return_value=[]) as summarize:
            _, scored, _ = cli.process_records(records, summary_limit=5)
        self.assertEqual(len(scored), 7)
        selected = summarize.call_args.args[0]
        self.assertEqual(len(selected), 5)
        self.assertGreaterEqual(selected[0].score, selected[-1].score)

    def test_reprocessing_without_crawl_does_not_save_history(self) -> None:
        state = storage.StorageState({"spiegel": [record("https://example.test/old", "Old robotics article")], "yahoo": []}, {"spiegel": [], "yahoo": []})
        batch = Mock(articles={}, failures={}, rate_limits={})
        with patch("web_intelligence.cli.get_state_path", return_value="temporary.json"), patch("web_intelligence.cli.storage.load_storage", return_value=state), patch("web_intelligence.cli.crawler.get_data", return_value=batch), patch("web_intelligence.cli.storage.save_storage") as save, patch("web_intelligence.cli.summarize_scored_articles", return_value=[]):
            self.assertEqual(cli.run(reprocess_existing=True, summary_limit=0), 0)
        save.assert_not_called()
        self.assertEqual(state.articles["spiegel"][0].title, "Old robotics article")


if __name__ == "__main__":
    unittest.main()
