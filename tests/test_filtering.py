from __future__ import annotations

from datetime import datetime, timezone
import unittest

from web_intelligence.filtering import evaluate_article
from web_intelligence.models import ArticleRecord


NOW = datetime(2026, 12, 16, tzinfo=timezone.utc).isoformat()


def record(title: object, url: object) -> ArticleRecord:
    return ArticleRecord("test", url, title, NOW, NOW)  # type: ignore[arg-type]


class FilteringTests(unittest.TestCase):
    def test_relevant_article_reports_topic(self) -> None:
        result = evaluate_article(record("Robotics automation improves factory production", "https://example.test/technology/robotics"))
        self.assertTrue(result.relevant)
        self.assertIn("robotics", result.matched_topics)
        self.assertIsNone(result.exclusion_reason)
        self.assertIn("robotics", result.matched_terms)

    def test_german_industrial_terms_are_relevant(self) -> None:
        result = evaluate_article(record("Neue Roboter für die industrielle Fertigung", "https://example.test/industrie/automatisierung"))
        self.assertTrue(result.relevant)
        self.assertIn("robotics", result.matched_topics)
        self.assertIn("manufacturing", result.matched_topics)
        self.assertIn("automatisierung", result.matched_terms)

    def test_ai_and_energy_variants_are_relevant(self) -> None:
        result = evaluate_article(record("KI und Wasserstoff: Digitalisierung der Energieversorgung", "https://example.test/technologie"))
        self.assertTrue(result.relevant)
        self.assertIn("artificial_intelligence", result.matched_topics)
        self.assertIn("energy_technology", result.matched_topics)

    def test_representative_german_terms_cover_every_category(self) -> None:
        cases = {
            "KI-gestützte neuronale Netze": "artificial_intelligence",
            "Prozessautomatisierung mit SPS in der Industrie": "industrial_automation",
            "Industrieroboter für die Montage": "robotics",
            "Neue Produktionsanlage für industrielle Fertigung": "manufacturing",
            "Batterietechnologie und Brennstoffzelle": "energy_technology",
            "Neue Konstruktionssoftware für die digitale Konstruktion": "engineering_and_industrial_software",
        }
        for title, category in cases.items():
            with self.subTest(title=title):
                result = evaluate_article(record(title, "https://example.test/technologie"))
                self.assertTrue(result.relevant)
                self.assertIn(category, result.matched_topics)

    def test_unrelated_german_title_is_not_accepted(self) -> None:
        result = evaluate_article(record("Unternehmen meldet gute Quartalszahlen", "https://example.test/wirtschaft"))
        self.assertFalse(result.relevant)
        self.assertEqual(result.exclusion_reason, "no configured topic match")

    def test_irrelevant_article_reports_exclusion(self) -> None:
        result = evaluate_article(record("Easy pasta recipe", "https://example.test/recipes/pasta"))
        self.assertFalse(result.relevant)
        self.assertIsNotNone(result.exclusion_reason)
        self.assertIn("URL pattern", result.exclusion_reason)

    def test_ambiguous_article_is_excluded_explainably(self) -> None:
        result = evaluate_article(record("Company announces leadership changes", "https://example.test/business"))
        self.assertFalse(result.relevant)
        self.assertEqual(result.exclusion_reason, "no configured topic match")
        self.assertEqual(result.matched_terms, ())

    def test_missing_or_malformed_fields_are_safe(self) -> None:
        missing = evaluate_article(record("", "https://example.test/article"))
        self.assertFalse(missing.relevant)
        self.assertEqual(missing.exclusion_reason, "missing title or URL")
        malformed = evaluate_article(None)  # type: ignore[arg-type]
        self.assertFalse(malformed.relevant)
        self.assertEqual(malformed.exclusion_reason, "malformed article record")


if __name__ == "__main__":
    unittest.main()
