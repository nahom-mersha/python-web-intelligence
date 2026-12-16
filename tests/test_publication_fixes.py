import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from web_intelligence.database import connect, persist_intelligence, initialize
from web_intelligence.models import ArticleRecord
from web_intelligence.cli import run

class PublicationFixTests(unittest.TestCase):
    def test_rejected_article_is_persisted_without_intelligence(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'db.sqlite'; article=ArticleRecord('s','https://x/rejected','Weather','2024','2024')
            persist_intelligence([], [], [], path, articles=[article])
            with connect(path) as db:
                self.assertEqual(db.execute('select count(*) from articles').fetchone()[0],1)
                self.assertEqual(db.execute('select count(*) from article_scores').fetchone()[0],0)
    def test_cli_returns_nonzero_on_sqlite_failure(self):
        with patch('web_intelligence.cli.crawler.get_data', side_effect=RuntimeError('x')):
            # Database-mode failures are covered without crawling in production paths.
            with patch('web_intelligence.cli.reports', side_effect=__import__('sqlite3').OperationalError('bad')):
                self.assertEqual(run(analytics=True), 1)
