import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from web_intelligence.database import connect, initialize
from web_intelligence.analytics import articles_by_source, articles_by_category, article_categorization_coverage, top_relevant_articles, summary_coverage, daily_ingestion, feedback_summary, feedback_assessment_analytics, feedback_by_source, feedback_by_category, score_distribution, reports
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
        self.assertEqual(summary_coverage(self.path)['not_tried'], 1)
        self.assertEqual([x['ingestion_date'] for x in daily_ingestion(self.path)], ['2024-01-01','2024-01-02'])
    def test_empty(self):
        empty = Path(self.tmp.name)/'empty.db'
        with connect(empty) as db: initialize(db)
        self.assertEqual(articles_by_source(empty), []); self.assertEqual(summary_coverage(empty)['total'], 0)
        self.assertEqual(summary_coverage(empty)['not_tried'], 0)
        self.assertEqual(summary_coverage(empty)['categorized_total'], 0)
        self.assertEqual(article_categorization_coverage(empty), {"categorized": 0, "uncategorized": 0})
        self.assertEqual(feedback_summary(empty), {'total': 0, 'relevant': 0, 'irrelevant': 0, 'relevance_percentage': 0.0})
        self.assertEqual(feedback_assessment_analytics(empty), {
            'categorical_distribution': [
                {'assessment': 'Relevant', 'count': 0},
                {'assessment': 'Irrelevant', 'count': 0},
                {'assessment': 'Skip', 'count': 0},
            ],
            'score_distribution': [
                {'score_range': '0–20', 'count': 0},
                {'score_range': '21–40', 'count': 0},
                {'score_range': '41–60', 'count': 0},
                {'score_range': '61–80', 'count': 0},
                {'score_range': '81–100', 'count': 0},
            ],
            'human_vs_automated': [],
        })
        self.assertEqual(feedback_by_source(empty), [])
        self.assertEqual(feedback_by_category(empty), [])
        self.assertEqual(score_distribution(empty), [])

    def test_summary_coverage_uses_distinct_categorized_articles_and_latest_attempt(self):
        path = Path(self.tmp.name) / 'summary-coverage.db'
        with connect(path) as db:
            initialize(db)
            ids = {}
            for url in ('success', 'failed', 'skipped', 'not-tried'):
                db.execute("INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)", ('s',url,url,'2026-01-01','2026-01-01'))
                ids[url] = db.execute('SELECT last_insert_rowid()').fetchone()[0]
            for category in ('Robotics', 'Manufacturing'):
                db.execute("INSERT INTO article_classifications VALUES(?,?,?,?)", (ids['success'], category, '[]', '2026-01-01'))
            for key, status, time in (('success','success','2025-01-01'),('success','failed','2026-01-01'),('failed','failed','2026-01-01'),('skipped','skipped','2026-01-01')):
                db.execute("INSERT INTO article_summaries(article_id,model,processed_at,status) VALUES(?,?,?,?)", (ids[key], 'm', time, status))
            for key in ('failed', 'skipped', 'not-tried'):
                db.execute("INSERT INTO article_classifications VALUES(?,?,?,?)", (ids[key], 'Robotics', '[]', '2026-01-01'))
        coverage = summary_coverage(path)
        self.assertEqual(coverage['success'], 0)
        self.assertEqual(coverage['failed'], 2)
        self.assertEqual(coverage['skipped'], 1)
        self.assertEqual(coverage['not_tried'], 1)
        self.assertEqual(coverage['categorized_total'], 4)
        self.assertEqual(sum(coverage[key] for key in ('success','failed','skipped','not_tried')), coverage['categorized_total'])

    def test_article_categorization_coverage_counts_distinct_articles_and_keeps_uncategorized(self):
        coverage = article_categorization_coverage(self.path)
        self.assertEqual(coverage, {"categorized": 3, "uncategorized": 0})
        with connect(self.path) as db:
            db.execute("INSERT INTO article_classifications VALUES(?,?,?,?)", (db.execute("SELECT article_id FROM articles WHERE url='u1'").fetchone()[0], 'Manufacturing', '[\"factory\"]', 'now'))
            db.execute("INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)", ('s','uncategorized','Uncategorized','now','now'))
        coverage = article_categorization_coverage(self.path)
        with connect(self.path) as db:
            total = db.execute("SELECT COUNT(DISTINCT article_id) FROM articles").fetchone()[0]
        self.assertEqual(coverage, {"categorized": 3, "uncategorized": 1})
        self.assertEqual(coverage["categorized"] + coverage["uncategorized"], total)

    def test_score_distribution_uses_latest_score_once_and_includes_unscored_articles(self):
        path = Path(self.tmp.name) / 'score-distribution.db'
        score_history = [
            ('latest-20', [(19, '2025-01-01'), (20, '2025-01-02')]),
            ('score-0', [(0, '2025-01-02')]),
            ('score-19', [(19, '2025-01-02')]),
            ('score-39', [(39, '2025-01-02')]),
            ('score-40', [(40, '2025-01-02')]),
            ('score-59', [(59, '2025-01-02')]),
            ('score-60', [(60, '2025-01-02')]),
            ('score-79', [(79, '2025-01-02')]),
            ('score-80', [(80, '2025-01-02')]),
            ('score-100', [(100, '2025-01-02')]),
            ('unscored', []),
        ]
        with connect(path) as db:
            initialize(db)
            for title, history in score_history:
                db.execute('INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)', ('test', title, title, '2025-01-01', '2025-01-01'))
                article_id = db.execute('SELECT last_insert_rowid()').fetchone()[0]
                for score, scored_at in history:
                    db.execute('INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)', (article_id, score, 'test', scored_at))

        self.assertEqual(score_distribution(path), [
            {'score_range': '0–19', 'article_count': 2},
            {'score_range': '20–39', 'article_count': 2},
            {'score_range': '40–59', 'article_count': 2},
            {'score_range': '60–79', 'article_count': 2},
            {'score_range': '80–100', 'article_count': 2},
            {'score_range': 'Not scored', 'article_count': 1},
        ])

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

    def test_feedback_assessment_analytics_excludes_missing_scores_and_uses_latest_automated_score(self):
        path = Path(self.tmp.name) / 'assessment-analytics.db'
        with connect(path) as db:
            initialize(db)
            ids = {}
            for name in ('relevant', 'irrelevant', 'skip', 'unscored', 'no-automated-score'):
                db.execute('INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)', ('test', name, name, 'now', 'now'))
                ids[name] = db.execute('SELECT last_insert_rowid()').fetchone()[0]
            for name, label, human_score in (
                ('relevant', 'relevant', 85),
                ('irrelevant', 'irrelevant', 10),
                ('skip', 'skip', None),
                ('unscored', 'relevant', None),
                ('no-automated-score', 'skip', 50),
            ):
                db.execute('INSERT INTO article_feedback(article_id,label,created_at,relevance_score) VALUES(?,?,?,?)', (ids[name], label, 'now', human_score))
            db.execute('INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)', (ids['relevant'], 40, 'old', '2026-01-01'))
            db.execute('INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)', (ids['relevant'], 90, 'latest', '2026-01-02'))
            db.execute('INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)', (ids['irrelevant'], 20, 'latest', '2026-01-02'))

        analytics = feedback_assessment_analytics(path)
        self.assertEqual(feedback_summary(path)['relevance_percentage'], 200.0 / 3.0)
        self.assertEqual(analytics['categorical_distribution'], [
            {'assessment': 'Relevant', 'count': 2},
            {'assessment': 'Irrelevant', 'count': 1},
            {'assessment': 'Skip', 'count': 2},
        ])
        self.assertEqual(analytics['score_distribution'], [
            {'score_range': '0–20', 'count': 1},
            {'score_range': '21–40', 'count': 0},
            {'score_range': '41–60', 'count': 1},
            {'score_range': '61–80', 'count': 0},
            {'score_range': '81–100', 'count': 1},
        ])
        self.assertEqual(analytics['human_vs_automated'], [
            {'human_score': 85, 'automated_score': 90},
            {'human_score': 10, 'automated_score': 20},
        ])

    def test_analytics_cli_displays_feedback_through_existing_report_path(self):
        with connect(self.path) as db:
            article_id = db.execute('SELECT article_id FROM articles ORDER BY article_id LIMIT 1').fetchone()[0]
            db.execute('INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)', (article_id, 'relevant', '2026-01-01T00:00:00+00:00'))
        output = StringIO()
        with patch.dict('os.environ', {'WEB_INTELLIGENCE_DB_PATH': str(self.path)}), redirect_stdout(output):
            self.assertEqual(cli.run(analytics=True), 0)
        self.assertIn('Feedback', output.getvalue())
        self.assertIn('100.0', output.getvalue())
