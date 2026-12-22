from __future__ import annotations
from datetime import datetime, timezone
import unittest
from unittest.mock import Mock, patch
from web_intelligence.models import ArticleRecord
from web_intelligence.summarization import extract_article_content, extract_article_text, summarize_article, summarize_scored_articles
NOW = datetime(2026, 12, 16, tzinfo=timezone.utc).isoformat()
ARTICLE = ArticleRecord("test", "https://example.test/article", "Robotics factory", NOW, NOW)
class SummaryTests(unittest.TestCase):
    def test_extract_article_text_uses_paragraphs(self):
        first = "First article fact with enough meaningful detail for validation. " * 3
        second = "Second article fact with enough meaningful detail for validation. " * 3
        response = Mock(text=f'<nav>ignore</nav><p>{first}</p><p>{second}</p>'); response.raise_for_status.return_value = None
        self.assertEqual(extract_article_text("https://example.test/article", fetch=Mock(return_value=response)), f"{first.strip()}\n{second.strip()}")
    def test_missing_key_is_graceful(self):
        result = summarize_article(ARTICLE, api_key="")
        self.assertFalse(result.success); self.assertIn("not configured", result.error)
    def test_subscription_page_is_rejected_before_api_call(self):
        response = Mock(text='<html><body><p>Subscribe to continue reading this article.</p></body></html>')
        response.raise_for_status.return_value = None
        extraction = extract_article_content(ARTICLE.url, fetch=Mock(return_value=response))
        self.assertFalse(extraction.success)
        self.assertIn("access", extraction.error)
        client = Mock()
        result = summarize_article(ARTICLE, api_key="test-key", content="Subscribe to continue reading this article.", client=client)
        self.assertFalse(result.success)
        client.chat.completions.create.assert_not_called()
    def test_exact_german_subscription_message_is_rejected(self):
        message = "Der Artikel ist nicht mehr abrufbar, weil der Link entweder älter als 30 Tage ist oder der Artikel bereits zehnmal geöffnet wurde..."
        response = Mock(text=f"<article><p>{message}</p></article>")
        response.raise_for_status.return_value = None
        extraction = extract_article_content(ARTICLE.url, fetch=Mock(return_value=response))
        self.assertFalse(extraction.success)
        self.assertIn("access", extraction.error)
        client = Mock()
        result = summarize_article(ARTICLE, api_key="test-key", content=message * 4, client=client)
        self.assertFalse(result.success)
        client.chat.completions.create.assert_not_called()
    def test_german_access_variants_are_rejected(self):
        variants = ("Artikel nicht mehr verfügbar", "Der Artikel ist nicht mehr abrufbar", "bereits zehnmal geöffnet")
        for variant in variants:
            result = summarize_article(ARTICLE, api_key="test-key", content=(variant + " ") * 40, client=Mock())
            self.assertFalse(result.success, variant)
            self.assertIn("access", result.error, variant)
    def test_split_german_message_with_boilerplate_is_rejected(self):
        response = Mock(text=("<main><p>Der Artikel ist nicht mehr abrufbar, weil der Link entweder älter als 30</p>"
                              "<p>Tage ist oder der Artikel bereits zehnmal geöffnet wurde.</p>"
                              "<p>Accept cookies and privacy policy.</p></main>"))
        response.raise_for_status.return_value = None
        extraction = extract_article_content(ARTICLE.url, fetch=Mock(return_value=response))
        self.assertFalse(extraction.success)
        self.assertIn("access", extraction.error)
    def test_genuine_article_text_still_passes_validation(self):
        content = "Industrial automation research describes a new production system. " * 20
        client = Mock()
        client.chat.completions.create.return_value.choices = [Mock(message=Mock(content="Valid summary."))]
        result = summarize_article(ARTICLE, api_key="test-key", content=content, client=client)
        self.assertTrue(result.success)
        client.chat.completions.create.assert_called_once()
    def test_article_container_excludes_navigation_and_related_content(self):
        body = " ".join(["Industrial automation production line details are described here." for _ in range(8)])
        html = f'<nav><p>{body}</p></nav><article><p>{body}</p><p>{body}</p></article><aside><p>{body}</p></aside>'
        response = Mock(text=html); response.raise_for_status.return_value = None
        extraction = extract_article_content(ARTICLE.url, fetch=Mock(return_value=response))
        self.assertTrue(extraction.success)
        self.assertNotIn("Subscribe", extraction.text)
        self.assertEqual(len(extraction.text.splitlines()), 2)
    def test_short_content_is_rejected_without_api_call(self):
        client = Mock()
        result = summarize_article(ARTICLE, api_key="test-key", content="Too short", client=client)
        self.assertFalse(result.success)
        self.assertIn("insufficient", result.error)
        client.chat.completions.create.assert_not_called()
    def test_mocked_groq_summary(self):
        client = Mock(); client.chat.completions.create.return_value.choices = [Mock(message=Mock(content="A concise summary."))]
        result = summarize_article(ARTICLE, api_key="test-key", content="Actual article body. " * 20, client=client)
        self.assertTrue(result.success); self.assertEqual(result.summary, "A concise summary."); self.assertEqual(result.model, "openai/gpt-oss-20b")
    def test_summary_prompt_requests_english_and_preserves_article_facts(self):
        client = Mock(); client.chat.completions.create.return_value.choices = [Mock(message=Mock(content="An English summary."))]
        result = summarize_article(ARTICLE, api_key="test-key", content="Article content. " * 20, client=client)
        self.assertTrue(result.success)
        prompt = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
        self.assertIn("in English", prompt)
        self.assertIn("2 to 4", prompt)
        self.assertIn("Use only the supplied article content", prompt)
        self.assertIn("do not invent facts", prompt)
        self.assertIn("names, dates, figures, and technical details", prompt)
    def test_api_error_is_sanitized(self):
        client = Mock(); client.chat.completions.create.side_effect = RuntimeError("secret test-key")
        result = summarize_article(ARTICLE, api_key="test-key", content="Body with enough article detail. " * 20, client=client)
        self.assertFalse(result.success); self.assertEqual(result.error, "Groq summarization failed")
    def test_high_scores_are_processed_first(self):
        high = Mock(article=ARTICLE, score=90); low = Mock(article=ArticleRecord("test", "https://example.test/low", "AI", NOW, NOW), score=10)
        with patch("web_intelligence.summarization.summarize_article", side_effect=lambda article: Mock(article_url=article.url)) as summarize:
            summarize_scored_articles([low, high])
        self.assertEqual([call.args[0].url for call in summarize.call_args_list], [ARTICLE.url, low.article.url])
if __name__ == "__main__": unittest.main()
