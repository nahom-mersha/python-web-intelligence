import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from web_intelligence.database import connect, initialize
from web_intelligence.analytics import articles_by_source, articles_by_category, top_relevant_articles, summary_coverage, daily_ingestion, feedback_summary, feedback_by_source, feedback_by_category, reports
from web_intelligence import cli

class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory(); self.path = Path(self.tmp.name) / 'a.db'
        with connect(self.path) as db:
            initialize(db)
            for source, url, title, day in [('s','u1','One','2024-01-02'),('s','u2','Two','2024-01-01'),('y','u3','Three','2024-01-02')]:
                db.execute('INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)',(source,url,title,day+'T00:00:00',day+'T00:00:00'))
            ids = {r['url']: r['article_id'] for r in db.execute('SELECT article_id,url FROM articles')}
            db.execute("INSERT INTO article_classifications VALUES(?,?,?,?)", (ids['u1'],'Robotics','["robot"]','now'))
            db.execute("INSERT INTO article_classifications VALUES(?,?,?,?)", (ids['u2'],'Robotics','["robot"]','now'))
            db.execute("INSERT INTO article_classifications VALUES(?,?,?,?)", (ids['u3'],'AI','["ai"]','now'))
            db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)",(ids['u1'],90,'high','now'))
            db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)",(ids['u2'],50,'low','now'))
            db.execute("INSERT INTO article_summaries(article_id,model,processed_at,status) VALUES(?,?,?,?)",(ids['u1'],'m','now','success'))
            db.execute("INSERT INTO article_summaries(article_id,model,processed_at,status) VALUES(?,?,?,?)",(ids['u2'],'m','now','failed'))
            db.commit()
    def tearDown(self): self.tmp.cleanup()
    def test_reports(self):
        self.assertEqual(articles_by_source(self.path)[0]['article_count'], 2)
        self.assertEqual(articles_by_category(self.path)[0]['article_count'], 2)
        self.assertEqual(top_relevant_articles(1,self.path)[0]['score'], 90)
        self.assertEqual(summary_coverage(self.path)['success_percentage'], 50.0)
        self.assertEqual([x['ingestion_date'] for x in daily_ingestion(self.path)], ['2024-01-01','2024-01-02'])
    def test_empty(self):
        empty = Path(self.tmp.name)/'empty.db'
        with connect(empty) as db: initialize(db)
        self.assertEqual(articles_by_source(empty), []); self.assertEqual(summary_coverage(empty)['total'], 0)
        self.assertEqual(feedback_summary(empty), {'total': 0, 'relevant': 0, 'irrelevant': 0, 'relevance_percentage': 0.0})
        self.assertEqual(feedback_by_source(empty), [])
        self.assertEqual(feedback_by_category(empty), [])

    def test_feedback_metrics_and_report_integration(self):
        with connect(self.path) as db:
            ids = {row['url']: row['article_id'] for row in db.execute('SELECT article_id,url FROM articles')}
            db.execute("INSERT INTO article_classifications VALUES(?,?,?,?)", (ids['u1'], 'AI', '[\"ai\"]', 'now'))
            db.execute("INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)", ('y','u4','Four','2024-01-03','2024-01-03'))
            unclassified_id = db.execute("SELECT article_id FROM articles WHERE url='u4'").fetchone()[0]
            for article_id, label in ((ids['u1'], 'relevant'), (ids['u2'], 'irrelevant'), (ids['u3'], 'relevant'), (unclassified_id, 'irrelevant')):
                db.execute('INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)', (article_id, label, '2026-01-01T00:00:00+00:00'))

        self.assertEqual(feedback_summary(self.path), {'total': 4, 'relevant': 2, 'irrelevant': 2, 'relevance_percentage': 50.0})
        self.assertEqual(feedback_by_source(self.path), [
            {'source': 's', 'total': 2, 'relevant': 1, 'irrelevant': 1, 'relevance_percentage': 50.0},
            {'source': 'y', 'total': 2, 'relevant': 1, 'irrelevant': 1, 'relevance_percentage': 50.0},
        ])
        categories = {row['category']: row for row in feedback_by_category(self.path)}
        self.assertEqual(categories['Robotics'], {'category': 'Robotics', 'total': 2, 'relevant': 1, 'irrelevant': 1, 'relevance_percentage': 50.0})
        self.assertEqual(categories['AI'], {'category': 'AI', 'total': 2, 'relevant': 2, 'irrelevant': 0, 'relevance_percentage': 100.0})
        self.assertEqual(categories['Unclassified'], {'category': 'Unclassified', 'total': 1, 'relevant': 0, 'irrelevant': 1, 'relevance_percentage': 0.0})

        data = reports(self.path)
        self.assertIn('feedback', data)
        feedback_rows = data['feedback']
        self.assertEqual(feedback_rows[0], {'group_type': 'overall', 'group': 'All feedback', **feedback_summary(self.path)})
        self.assertEqual(sum(row['group_type'] == 'source' for row in feedback_rows), len(feedback_by_source(self.path)))
        self.assertEqual(sum(row['group_type'] == 'category' for row in feedback_rows), len(feedback_by_category(self.path)))

    def test_analytics_cli_displays_feedback_through_existing_report_path(self):
        with connect(self.path) as db:
            article_id = db.execute('SELECT article_id FROM articles ORDER BY article_id LIMIT 1').fetchone()[0]
            db.execute('INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)', (article_id, 'relevant', '2026-01-01T00:00:00+00:00'))
        output = StringIO()
        with patch.dict('os.environ', {'WEB_INTELLIGENCE_DB_PATH': str(self.path)}), redirect_stdout(output):
            self.assertEqual(cli.run(analytics=True), 0)
        self.assertIn('Feedback', output.getvalue())
        self.assertIn('100.0', output.getvalue())
