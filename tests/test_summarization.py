from __future__ import annotations
from datetime import datetime, timezone
import unittest
from unittest.mock import Mock, patch
from web_intelligence.models import ArticleRecord
from web_intelligence.summarization import extract_article_text, summarize_article, summarize_scored_articles
NOW = datetime(2026, 12, 16, tzinfo=timezone.utc).isoformat()
ARTICLE = ArticleRecord("test", "https://example.test/article", "Robotics factory", NOW, NOW)
class SummaryTests(unittest.TestCase):
    def test_extract_article_text_uses_paragraphs(self):
        response = Mock(text='<nav>ignore</nav><p>First fact.</p><p>Second fact.</p>'); response.raise_for_status.return_value = None
        self.assertEqual(extract_article_text("https://example.test/article", fetch=Mock(return_value=response)), "First fact.\nSecond fact.")
    def test_missing_key_is_graceful(self):
        result = summarize_article(ARTICLE, api_key="")
        self.assertFalse(result.success); self.assertIn("not configured", result.error)
    def test_mocked_groq_summary(self):
        client = Mock(); client.chat.completions.create.return_value.choices = [Mock(message=Mock(content="A concise summary."))]
        result = summarize_article(ARTICLE, api_key="test-key", content="Actual article body.", client=client)
        self.assertTrue(result.success); self.assertEqual(result.summary, "A concise summary."); self.assertEqual(result.model, "openai/gpt-oss-20b")
    def test_api_error_is_sanitized(self):
        client = Mock(); client.chat.completions.create.side_effect = RuntimeError("secret test-key")
        result = summarize_article(ARTICLE, api_key="test-key", content="Body", client=client)
        self.assertFalse(result.success); self.assertEqual(result.error, "Groq summarization failed")
    def test_high_scores_are_processed_first(self):
        high = Mock(article=ARTICLE, score=90); low = Mock(article=ArticleRecord("test", "https://example.test/low", "AI", NOW, NOW), score=10)
        with patch("web_intelligence.summarization.summarize_article", side_effect=lambda article: Mock(article_url=article.url)) as summarize:
            summarize_scored_articles([low, high])
        self.assertEqual([call.args[0].url for call in summarize.call_args_list], [ARTICLE.url, low.article.url])
if __name__ == "__main__": unittest.main()
