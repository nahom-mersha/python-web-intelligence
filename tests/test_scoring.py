from __future__ import annotations

from datetime import datetime, timezone
import unittest

from web_intelligence.classification import classify_article
from web_intelligence.models import ArticleRecord
from web_intelligence.scoring import (
    DEFAULT_CATEGORY_WEIGHTS,
    INDUSTRIAL_PRIORITY_CATEGORIES,
    INDUSTRIAL_RELEVANCE_BONUS,
    TITLE_KEYWORD_POINTS,
    score_article,
    scoring_methodology,
)

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc).isoformat()


def article(title: object, url: object) -> ArticleRecord:
    return ArticleRecord("test", url, title, NOW, NOW)  # type: ignore[arg-type]


class ScoringTests(unittest.TestCase):
    def test_scoring_methodology_reflects_active_rules(self) -> None:
        methodology = scoring_methodology()
        self.assertEqual(methodology["category_weights"], DEFAULT_CATEGORY_WEIGHTS)
        self.assertEqual(methodology["industrial_priority_categories"], tuple(sorted(INDUSTRIAL_PRIORITY_CATEGORIES)))
        self.assertEqual(methodology["title_keyword_points"], TITLE_KEYWORD_POINTS)
        self.assertEqual(methodology["industrial_bonus"], INDUSTRIAL_RELEVANCE_BONUS)
        self.assertEqual((methodology["minimum_score"], methodology["maximum_score"]), (0, 100))
        self.assertIn("Case-insensitive substring match", methodology["keyword_matching"])

    def test_scoring_methodology_reflects_changed_constants(self) -> None:
        from unittest.mock import patch

        with patch("web_intelligence.scoring.DEFAULT_CATEGORY_WEIGHTS", {"Example": 42}), \
             patch("web_intelligence.scoring.TITLE_KEYWORD_POINTS", 7), \
             patch("web_intelligence.scoring.INDUSTRIAL_RELEVANCE_BONUS", 12):
            methodology = scoring_methodology()
        self.assertEqual(methodology["category_weights"], {"Example": 42})
        self.assertEqual(methodology["title_keyword_points"], 7)
        self.assertEqual(methodology["industrial_bonus"], 12)

    def test_high_priority_score_is_bounded(self) -> None:
        result = score_article(classify_article(article("AI robotics automation manufacturing factory", "https://example.test/industrial/robotics")))
        self.assertGreaterEqual(result.score, 70)
        self.assertLessEqual(result.score, 100)
        self.assertTrue(result.matched_factors)
        self.assertIn("Score", result.explanation)

    def test_medium_energy_score(self) -> None:
        result = score_article(classify_article(article("New hydrogen energy storage technology", "https://example.test/energy")))
        self.assertGreater(result.score, 0)
        self.assertLess(result.score, 70)

    def test_low_single_ai_category_score(self) -> None:
        result = score_article(classify_article(article("AI policy discussion", "https://example.test/policy")))
        self.assertGreater(result.score, 0)
        self.assertLess(result.score, 50)

    def test_zero_score_for_no_match(self) -> None:
        result = score_article(classify_article(article("Quarterly company results", "https://example.test/business")))
        self.assertEqual(result.score, 0)
        self.assertIn("no matching factors", result.explanation)

    def test_malformed_article_scores_zero(self) -> None:
        result = score_article(classify_article(None))  # type: ignore[arg-type]
        self.assertEqual(result.score, 0)
        self.assertIn("malformed", result.explanation)


if __name__ == "__main__":
    unittest.main()
