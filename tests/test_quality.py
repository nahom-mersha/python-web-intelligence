import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from web_intelligence.database import connect, initialize
from web_intelligence.quality import run_quality_checks

class QualityTests(unittest.TestCase):
    def test_clean_and_empty_database(self):
        with TemporaryDirectory() as d:
            path = Path(d)/'q.db'
            with connect(path) as db: initialize(db)
            self.assertEqual(run_quality_checks(path).status, 'pass')
            self.assertEqual(sum(c.affected_records for c in run_quality_checks(path).checks), 0)
    def test_missing_classification_and_empty_success(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'q.db'
            with connect(path) as db:
                initialize(db); db.execute("INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES('s','u','t','bad','2024-01-01')"); aid=db.execute('SELECT last_insert_rowid()').fetchone()[0]
                db.execute("INSERT INTO article_summaries(article_id,model,processed_at,status,summary) VALUES(?,?,?,?,?)",(aid,'m','now','success','')); db.commit()
            report=run_quality_checks(path); names={c.name:c.affected_records for c in report.checks}
            self.assertEqual(report.status,'fail'); self.assertEqual(names['missing_classifications'],1); self.assertEqual(names['empty_successful_summaries'],1); self.assertEqual(names['invalid_timestamps'],1)
