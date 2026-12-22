from __future__ import annotations

from datetime import datetime, timezone
from io import StringIO
from unittest import TestCase
from unittest.mock import Mock, patch
from contextlib import redirect_stdout

from web_intelligence import cli
from web_intelligence.models import ArticleRecord
from web_intelligence.summarization import SummaryResult


NOW = datetime(2026, 12, 16, tzinfo=timezone.utc).isoformat()


class CliOutputTests(TestCase):
    def test_process_records_prints_structured_sections_and_summary_statuses(self):
        article = ArticleRecord("spiegel", "https://example.test/article", "A very long robotics article title", NOW, NOW)
        summaries = [
            SummaryResult(article.url, "A successful summary.", "test-model", True),
            SummaryResult("https://example.test/skipped", None, "test-model", False, "insufficient meaningful article text"),
        ]
        other = ArticleRecord("spiegel", "https://example.test/skipped", "Skipped article", NOW, NOW)
        output = StringIO()
        with patch("web_intelligence.cli.summarize_scored_articles", return_value=summaries), patch("web_intelligence.cli.persist_intelligence"), redirect_stdout(output):
            cli.process_records([article, other], summary_limit=None)
        text = output.getvalue()
        self.assertIn("FILTERING", text)
        self.assertIn("RELEVANCE SCORING", text)
        self.assertIn("AI SUMMARISATION", text)
        self.assertIn("Successful: 1  Failed: 0  Skipped (content validation): 1", text)
        self.assertIn("A successful summary.", text)


if __name__ == "__main__":
    import unittest
    unittest.main()
