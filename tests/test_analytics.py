import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from web_intelligence.database import connect, initialize
from web_intelligence.analytics import articles_by_source, articles_by_category, top_relevant_articles, summary_coverage, daily_ingestion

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
