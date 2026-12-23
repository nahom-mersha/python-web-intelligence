from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from web_intelligence.database import connect, initialize
from web_intelligence.reporting import build_daily_report, fetch_daily_articles, generate_daily_report


class ReportingTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "report.db"
        with connect(self.db_path) as db:
            initialize(db)
            rows = [
                ("spiegel", "u1", "Zweiter Artikel – München", "2026-12-23T07:00:00+00:00"),
                ("yahoo", "u2", "First article", "2026-12-23T10:00:00+00:00"),
                ("spiegel", "u3", "Older article", "2026-12-22T10:00:00+00:00"),
            ]
            for source, url, title, first_seen in rows:
                db.execute("INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)", (source, url, title, first_seen, first_seen))
            ids = {row["url"]: row["article_id"] for row in db.execute("SELECT article_id,url FROM articles")}
            db.execute("INSERT INTO article_classifications VALUES(?,?,?,?)", (ids["u1"], "Robotics", '["roboter"]', "2026-12-23T12:00:00+00:00"))
            db.execute("INSERT INTO article_classifications VALUES(?,?,?,?)", (ids["u1"], "Manufacturing", '["fertigung"]', "2026-12-23T12:00:00+00:00"))
            db.execute("INSERT INTO article_classifications VALUES(?,?,?,?)", (ids["u2"], "Energy Technology", '["energy"]', "2026-12-23T12:00:00+00:00"))
            db.execute("INSERT INTO article_scores VALUES(?,?,?,?,?)", (None, ids["u1"], 90, "high relevance", "2026-12-23T12:00:00+00:00"))
            db.execute("INSERT INTO article_scores VALUES(?,?,?,?,?)", (None, ids["u2"], 40, "lower relevance", "2026-12-23T12:00:00+00:00"))
            db.execute("INSERT INTO article_summaries(article_id,summary,model,processed_at,status,error) VALUES(?,?,?,?,?,?)", (ids["u1"], "Zusammenfassung mit Unicode – Details.", "model", "2026-12-23T12:01:00+00:00", "success", None))
            db.execute("INSERT INTO article_summaries(article_id,summary,model,processed_at,status,error) VALUES(?,?,?,?,?,?)", (ids["u2"], None, "model", "2026-12-23T12:01:00+00:00", "failed", "not available"))
            db.commit()

    def tearDown(self):
        self.tmp.cleanup()

    def test_fetch_filters_by_berlin_reporting_day_and_orders_score(self):
        articles = fetch_daily_articles(date(2026, 12, 23), self.db_path)
        self.assertEqual([article["url"] for article in articles], ["u1", "u2"])
        self.assertEqual(articles[0]["score"], 90)
        self.assertEqual(articles[0]["category"], "Manufacturing, Robotics")

    def test_report_contains_counts_unicode_summaries_and_missing_summary(self):
        report = build_daily_report(date(2026, 12, 23), self.db_path)
        self.assertIn("Total newly discovered articles: 2", report)
        self.assertIn("spiegel: 1", report)
        self.assertIn("Manufacturing, Robotics", report)
        self.assertIn("Zusammenfassung mit Unicode – Details.", report)
        self.assertIn("Summary status", report)
        self.assertIn("failed: 1", report)
        self.assertIn("Summary status: failed", report)

    def test_empty_day_is_reported(self):
        report = build_daily_report(date(2026, 12, 24), self.db_path)
        self.assertIn("Total newly discovered articles: 0", report)
        self.assertIn("No new articles were discovered on this date.", report)

    def test_partial_source_failure_is_disclosed_only_when_provided(self):
        partial = build_daily_report(date(2026, 12, 23), self.db_path, source_failures={"yahoo": "HTTP 429; cooldown"})
        complete = build_daily_report(date(2026, 12, 23), self.db_path)
        self.assertIn("SOURCE COVERAGE WARNING", partial)
        self.assertIn("yahoo: HTTP 429; cooldown", partial)
        self.assertNotIn("SOURCE COVERAGE WARNING", complete)

    def test_report_file_name_and_utf8_contents(self):
        output_dir = Path(self.tmp.name) / "reports"
        report_path = generate_daily_report(date(2026, 12, 23), self.db_path, output_dir)
        self.assertEqual(report_path.name, "daily_report_2026-12-23.txt")
        self.assertIn("München", report_path.read_text(encoding="utf-8"))

