from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from web_intelligence.email_delivery import EmailDeliveryError, send_report_email
from web_intelligence import cli


CONFIG = {
    "SMTP_HOST": "smtp.gmail.com",
    "SMTP_PORT": "587",
    "SMTP_USERNAME": "sender@example.com",
    "SMTP_PASSWORD": "app-password-not-real",
    "EMAIL_SENDER": "sender@example.com",
    "EMAIL_RECIPIENT": "recipient@example.com",
}


class FakeSMTP:
    instances = []

    def __init__(self, host, port):
        self.host, self.port = host, port
        self.starttls_called = False
        self.login_args = None
        self.message = None
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def starttls(self):
        self.starttls_called = True

    def login(self, username, password):
        self.login_args = (username, password)

    def send_message(self, message):
        self.message = message


class EmailDeliveryTests(TestCase):
    def setUp(self):
        FakeSMTP.instances.clear()
        self.tmp = TemporaryDirectory()
        self.report = Path(self.tmp.name) / "daily_report_2026-12-23.txt"
        self.report.write_text("Übersicht – wichtige Details\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_sends_utf8_attachment_with_gmail_starttls(self):
        send_report_email(self.report, CONFIG, FakeSMTP)
        smtp = FakeSMTP.instances[0]
        self.assertEqual((smtp.host, smtp.port), ("smtp.gmail.com", 587))
        self.assertTrue(smtp.starttls_called)
        self.assertEqual(smtp.login_args, ("sender@example.com", "app-password-not-real"))
        self.assertEqual(smtp.message["From"], "sender@example.com")
        self.assertEqual(smtp.message["To"], "recipient@example.com")
        self.assertEqual(smtp.message["Subject"], "Python News Intelligence Daily Report - 2026-12-23")
        attachment = list(smtp.message.iter_attachments())[0]
        self.assertEqual(attachment.get_filename(), self.report.name)
        self.assertEqual(attachment.get_content_type(), "text/plain")
        self.assertIn("Übersicht – wichtige Details", attachment.get_content())

    def test_missing_configuration_is_reported_without_connecting(self):
        with self.assertRaisesRegex(EmailDeliveryError, "SMTP_PASSWORD"):
            send_report_email(self.report, {**CONFIG, "SMTP_PASSWORD": ""}, FakeSMTP)
        self.assertEqual(FakeSMTP.instances, [])

    def test_invalid_port_is_reported_without_connecting(self):
        with self.assertRaisesRegex(EmailDeliveryError, "SMTP_PORT"):
            send_report_email(self.report, {**CONFIG, "SMTP_PORT": "not-a-port"}, FakeSMTP)
        self.assertEqual(FakeSMTP.instances, [])

    def test_missing_report_file_is_reported(self):
        with self.assertRaisesRegex(EmailDeliveryError, "Could not read report file"):
            send_report_email(Path(self.tmp.name) / "missing.txt", CONFIG, FakeSMTP)

    def test_smtp_failures_do_not_expose_password(self):
        smtp_factory = Mock()
        smtp_factory.side_effect = OSError("connection failed app-password-not-real")
        with self.assertRaises(EmailDeliveryError) as context:
            send_report_email(self.report, CONFIG, smtp_factory)
        self.assertNotIn(CONFIG["SMTP_PASSWORD"], str(context.exception))

    def test_send_email_requires_daily_report(self):
        with self.assertRaises(SystemExit) as context:
            cli.main(["--send-email"])
        self.assertEqual(context.exception.code, 2)

    def test_send_email_is_accepted_with_daily_report_or_combined_mode(self):
        with patch("web_intelligence.cli.run", return_value=0) as run:
            self.assertEqual(cli.main(["--daily-report", "--send-email"]), 0)
            self.assertEqual(cli.main(["--run-daily-report", "--send-email"]), 0)
        self.assertEqual(run.call_count, 2)

    def test_conflicting_report_modes_are_rejected(self):
        with self.assertRaises(SystemExit) as context:
            cli.main(["--run-daily-report", "--daily-report"])
        self.assertEqual(context.exception.code, 2)

    def test_combined_mode_cannot_use_database_only_modes(self):
        with self.assertRaises(SystemExit) as context:
            cli.main(["--run-daily-report", "--analytics"])
        self.assertEqual(context.exception.code, 2)

