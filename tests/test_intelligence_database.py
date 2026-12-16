import tempfile
import unittest
from pathlib import Path
from web_intelligence.database import connect, persist_intelligence
from web_intelligence.models import ArticleRecord
from web_intelligence.classification import ClassificationResult
from web_intelligence.scoring import ScoringResult
from web_intelligence.summarization import SummaryResult

class IntelligenceDatabaseTests(unittest.TestCase):
    def test_results_are_deduplicated(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'i.db'
            article = ArticleRecord('s','https://x/a','Automation','2024','2024')
            classification = ClassificationResult(article, ('Industrial Automation',), {'Industrial Automation': ('automation',)})
            score = ScoringResult(article, 80, ('x',), 'Score 80/100.')
            summary = SummaryResult(article.url, 'A summary.', 'model', True)
            persist_intelligence([classification], [score], [summary], path)
            persist_intelligence([classification], [score], [summary], path)
            with connect(path) as db:
                self.assertEqual(db.execute('select count(*) from articles').fetchone()[0], 1)
                self.assertEqual(db.execute('select count(*) from article_classifications').fetchone()[0], 1)
                self.assertEqual(db.execute('select count(*) from article_scores').fetchone()[0], 1)
                self.assertEqual(db.execute('select count(*) from article_summaries').fetchone()[0], 1)

    def test_failed_summary_is_recorded(self):
        with tempfile.TemporaryDirectory() as d:
            article = ArticleRecord('s','https://x/b','Robotics','2024','2024')
            persist_intelligence([ClassificationResult(article)], [], [SummaryResult(article.url, '', 'model', False, 'unavailable')], Path(d)/'i.db')
            with connect(Path(d)/'i.db') as db:
                self.assertEqual(db.execute('select status from article_summaries').fetchone()[0], 'failed')
