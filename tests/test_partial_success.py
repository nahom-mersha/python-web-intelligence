from unittest import TestCase
from unittest.mock import Mock, patch

from web_intelligence import cli, crawler, storage
from web_intelligence.email_delivery import EmailDeliveryError
from web_intelligence.models import Article


ARTICLE = Article("spiegel", "https://example.test/article", "Robotics article")


class PartialSuccessTests(TestCase):
    def test_shared_runner_reports_stages_limit_and_source_failure_details(self):
        state = storage.StorageState({"spiegel": [], "yahoo": []}, {"spiegel": [], "yahoo": []})
        batch = crawler.CrawlBatch({"spiegel": [ARTICLE]}, {"yahoo": "offline"}, {})
        events = []
        with patch("web_intelligence.cli.get_state_path", return_value="state.json"), \
             patch("web_intelligence.cli.storage.load_storage", return_value=state), \
             patch("web_intelligence.cli.crawler.get_data", return_value=batch), \
             patch("web_intelligence.cli.storage.update_history", return_value={"spiegel": [ARTICLE]}), \
             patch("web_intelligence.cli.storage.save_storage"), \
             patch("web_intelligence.cli.process_records", return_value=({}, [Mock(), Mock()], [])) as process, \
             patch("web_intelligence.cli.notify_user"):
            result = cli.run_pipeline(new_article_summary_limit=1, progress=lambda name, status: events.append((name, status)))
        self.assertEqual(result.status, 2)
        self.assertEqual(result.new_articles, 1)
        self.assertEqual(result.source_failures, (("yahoo", "offline"),))
        self.assertIn(("collection", "partial"), events)
        self.assertEqual(process.call_args.args[2], 1)

    def test_runner_email_enabled_disabled_and_email_failure_separate(self):
        state = storage.StorageState({"spiegel": [], "yahoo": []}, {"spiegel": [], "yahoo": []})
        batch = crawler.CrawlBatch({"spiegel": [ARTICLE]}, {}, {})
        with patch("web_intelligence.cli.get_state_path", return_value="state.json"), \
             patch("web_intelligence.cli.storage.load_storage", return_value=state), \
             patch("web_intelligence.cli.crawler.get_data", return_value=batch), \
             patch("web_intelligence.cli.storage.update_history", return_value={"spiegel": [ARTICLE]}), \
             patch("web_intelligence.cli.storage.save_storage"), \
             patch("web_intelligence.cli.process_records", return_value=({}, [], [])), \
             patch("web_intelligence.email_delivery.send_execution_report_email") as email:
            disabled = cli.run_pipeline(send_execution_email=False)
            email.assert_not_called()
            email.side_effect = cli.EmailDeliveryError("smtp unavailable")
            enabled = cli.run_pipeline(send_execution_email=True)
        email.assert_called_once()
        self.assertEqual(disabled.email_status, "not requested")
        self.assertEqual(enabled.status, 0)
        self.assertIn("failed", enabled.email_status)

    def _run_with_batch(self, batch, **kwargs):
        state = storage.StorageState({"spiegel": [], "yahoo": []}, {"spiegel": [], "yahoo": []})
        with patch("web_intelligence.cli.get_state_path", return_value="state.json"), \
             patch("web_intelligence.cli.storage.load_storage", return_value=state), \
             patch("web_intelligence.cli.crawler.get_data", return_value=batch), \
             patch("web_intelligence.cli.storage.update_history", return_value={"spiegel": []}), \
             patch("web_intelligence.cli.storage.save_storage"), \
             patch("web_intelligence.cli.process_records", return_value=({}, [], [])), \
             patch("web_intelligence.cli.notify_user"):
            return cli.run(**kwargs)

    def test_all_sources_succeed_returns_zero(self):
        batch = crawler.CrawlBatch({"spiegel": [ARTICLE], "yahoo": [ARTICLE]}, {}, {})
        self.assertEqual(self._run_with_batch(batch), 0)

    def test_all_sources_succeed_with_zero_articles_returns_zero(self):
        batch = crawler.CrawlBatch({"spiegel": [], "yahoo": []}, {}, {})
        self.assertEqual(self._run_with_batch(batch), 0)

    def test_usable_source_plus_failure_returns_two(self):
        batch = crawler.CrawlBatch({"spiegel": [ARTICLE]}, {"yahoo": "HTTP 429"}, {"yahoo": "retry"})
        self.assertEqual(self._run_with_batch(batch), 2)

    def test_empty_successful_source_plus_failure_returns_one(self):
        batch = crawler.CrawlBatch({"spiegel": []}, {"yahoo": "offline"}, {})
        self.assertEqual(self._run_with_batch(batch), 1)

    def test_all_sources_fail_returns_one(self):
        batch = crawler.CrawlBatch({}, {"spiegel": "offline", "yahoo": "HTTP 429"}, {"yahoo": "retry"})
        self.assertEqual(self._run_with_batch(batch), 1)

    def test_storage_failure_returns_one(self):
        state = storage.StorageState({"spiegel": [], "yahoo": []}, {"spiegel": [], "yahoo": []})
        batch = crawler.CrawlBatch({"spiegel": [ARTICLE]}, {}, {})
        with patch("web_intelligence.cli.get_state_path", return_value="state.json"), \
             patch("web_intelligence.cli.storage.load_storage", return_value=state), \
             patch("web_intelligence.cli.crawler.get_data", return_value=batch), \
             patch("web_intelligence.cli.storage.update_history", return_value={"spiegel": []}), \
             patch("web_intelligence.cli.storage.save_storage", side_effect=storage.StorageError("disk error")):
            self.assertEqual(cli.run(), 1)

    def test_combined_mode_reports_and_emails_after_complete_or_partial_success(self):
        for status, failures in ((0, {}), (2, {"yahoo": "HTTP 429"})):
            with self.subTest(status=status):
                with patch("web_intelligence.cli._run_pipeline", return_value=status) as pipeline, \
                     patch("web_intelligence.cli.generate_daily_report", return_value="report.txt") as report, \
                     patch("web_intelligence.cli.send_report_email") as email:
                    result = cli.run(run_daily_report=True, send_email=True)
                self.assertEqual(result, status)
                pipeline.assert_called_once()
                report.assert_called_once()
                email.assert_called_once_with("report.txt")

    def test_partial_failure_mapping_reaches_report_and_email(self):
        def partial_pipeline(_reprocess, _limit, failure_output):
            failure_output.update({"yahoo": "HTTP 429"})
            return 2

        with patch("web_intelligence.cli._run_pipeline", side_effect=partial_pipeline), \
             patch("web_intelligence.cli.generate_daily_report", return_value="partial-report.txt") as report, \
             patch("web_intelligence.cli.send_report_email") as email:
            result = cli.run(run_daily_report=True, send_email=True)
        self.assertEqual(result, 2)
        report.assert_called_once_with(source_failures={"yahoo": "HTTP 429"})
        email.assert_called_once_with("partial-report.txt")

    def test_combined_mode_report_failure_returns_one_without_email(self):
        for pipeline_status in (0, 2):
            with self.subTest(pipeline_status=pipeline_status):
                with patch("web_intelligence.cli._run_pipeline", return_value=pipeline_status), \
                     patch("web_intelligence.cli.generate_daily_report", side_effect=OSError("report disk error")) as report, \
                     patch("web_intelligence.cli.send_report_email") as email:
                    self.assertEqual(cli.run(run_daily_report=True, send_email=True), 1)
                report.assert_called_once()
                email.assert_not_called()

    def test_combined_mode_email_failure_returns_one(self):
        for pipeline_status in (0, 2):
            with self.subTest(pipeline_status=pipeline_status):
                with patch("web_intelligence.cli._run_pipeline", return_value=pipeline_status), \
                     patch("web_intelligence.cli.generate_daily_report", return_value="report.txt") as report, \
                     patch("web_intelligence.cli.send_report_email", side_effect=EmailDeliveryError("SMTP error")) as email:
                    self.assertEqual(cli.run(run_daily_report=True, send_email=True), 1)
                report.assert_called_once()
                email.assert_called_once_with("report.txt")

    def test_unexpected_storage_update_error_returns_one(self):
        state = storage.StorageState({"spiegel": [], "yahoo": []}, {"spiegel": [], "yahoo": []})
        batch = crawler.CrawlBatch({"spiegel": [ARTICLE]}, {}, {})
        with patch("web_intelligence.cli.get_state_path", return_value="state.json"), \
             patch("web_intelligence.cli.storage.load_storage", return_value=state), \
             patch("web_intelligence.cli.crawler.get_data", return_value=batch), \
             patch("web_intelligence.cli.storage.update_history", side_effect=RuntimeError("unexpected update")):
            self.assertEqual(cli.run(), 1)

    def test_unexpected_rate_limit_state_error_returns_one(self):
        state = storage.StorageState({"spiegel": [], "yahoo": []}, {"spiegel": [], "yahoo": []})
        batch = crawler.CrawlBatch({"spiegel": [ARTICLE]}, {}, {})
        with patch("web_intelligence.cli.get_state_path", return_value="state.json"), \
             patch("web_intelligence.cli.storage.load_storage", return_value=state), \
             patch("web_intelligence.cli.crawler.get_data", return_value=batch), \
             patch("web_intelligence.cli.storage.update_history", return_value={"spiegel": []}), \
             patch("web_intelligence.cli.storage.apply_rate_limits", side_effect=RuntimeError("unexpected rate limit state")):
            self.assertEqual(cli.run(), 1)

    def test_combined_mode_does_not_report_or_email_after_critical_failure(self):
        with patch("web_intelligence.cli._run_pipeline", return_value=1), \
             patch("web_intelligence.cli.generate_daily_report") as report, \
             patch("web_intelligence.cli.send_report_email") as email:
            self.assertEqual(cli.run(run_daily_report=True, send_email=True), 1)
        report.assert_not_called()
        email.assert_not_called()
