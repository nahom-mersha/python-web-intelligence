from __future__ import annotations

from datetime import datetime, timezone
import unittest

from web_intelligence.classification import classify_article
from web_intelligence.models import ArticleRecord

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc).isoformat()


def article(title: object, url: object) -> ArticleRecord:
    return ArticleRecord("test", url, title, NOW, NOW)  # type: ignore[arg-type]


class ClassificationTests(unittest.TestCase):
    def test_single_category_with_keyword_evidence(self) -> None:
        result = classify_article(article("New robotics platform", "https://example.test/technology"))
        self.assertEqual(result.categories, ("Robotics",))
        self.assertEqual(result.matched_keywords, {"Robotics": ("robotics",)})

    def test_multi_category_article(self) -> None:
        result = classify_article(article("AI robotics for smart factory manufacturing", "https://example.test/automation"))
        self.assertEqual(result.categories, ("Artificial Intelligence", "Industrial Automation", "Robotics", "Manufacturing"))
        self.assertIn("smart factory", result.matched_keywords["Manufacturing"])

    def test_german_keywords_classify_all_categories(self) -> None:
        cases = {
            "Künstliche Intelligenz und neuronale Netze": "Artificial Intelligence",
            "Industrielle Automatisierung mit Prozessautomatisierung": "Industrial Automation",
            "Serviceroboter und autonome Roboter": "Robotics",
            "Industrielle Fertigung in der Produktionsanlage": "Manufacturing",
            "Erneuerbare Energien und Wasserstofftechnologie": "Energy Technology",
            "Ingenieursoftware für digitale Konstruktion": "Engineering Software",
        }
        for title, category in cases.items():
            with self.subTest(title=title):
                self.assertIn(category, classify_article(article(title, "https://example.test/technologie")).categories)

    def test_no_match_is_not_an_error(self) -> None:
        result = classify_article(article("Quarterly company results", "https://example.test/business"))
        self.assertEqual(result.categories, ())
        self.assertEqual(result.matched_keywords, {})
        self.assertIsNone(result.error)

    def test_malformed_article_is_safe(self) -> None:
        self.assertEqual(classify_article(article("", "https://example.test/article")).error, "missing title or URL")
        self.assertEqual(classify_article(None).error, "malformed article record")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
