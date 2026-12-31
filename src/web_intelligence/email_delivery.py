"""Email delivery for generated daily intelligence reports."""

from __future__ import annotations

from dataclasses import dataclass
from email.message import EmailMessage
import os
from pathlib import Path
import smtplib
from datetime import datetime, timezone


class EmailDeliveryError(RuntimeError):
    """A report could not be delivered by email."""


@dataclass(frozen=True)
class SMTPConfig:
    host: str
    port: int
    username: str
    password: str
    sender: str
    recipient: str


def _read_config(environ: dict[str, str] | None = None) -> SMTPConfig:
    values = environ if environ is not None else os.environ
    names = ("SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "EMAIL_SENDER", "EMAIL_RECIPIENT")
    missing = [name for name in names if not values.get(name)]
    if missing:
        raise EmailDeliveryError(f"Email configuration is missing: {', '.join(missing)}")
    try:
        port = int(values["SMTP_PORT"])
    except (TypeError, ValueError) as exc:
        raise EmailDeliveryError("SMTP_PORT must be a valid integer.") from exc
    if not 1 <= port <= 65535:
        raise EmailDeliveryError("SMTP_PORT must be between 1 and 65535.")
    return SMTPConfig(values["SMTP_HOST"], port, values["SMTP_USERNAME"], values["SMTP_PASSWORD"], values["EMAIL_SENDER"], values["EMAIL_RECIPIENT"])


def _subject(report_path: Path) -> str:
    prefix = "daily_report_"
    report_date = report_path.stem.removeprefix(prefix) or report_path.stem
    return f"Python News Intelligence Daily Report - {report_date}"


def send_report_email(report_path: str | Path, environ: dict[str, str] | None = None, smtp_factory=smtplib.SMTP) -> None:
    """Send an existing UTF-8 daily report as a text attachment via STARTTLS."""
    path = Path(report_path)
    try:
        report_text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise EmailDeliveryError(f"Could not read report file: {path}") from exc
    config = _read_config(environ)
    message = EmailMessage()
    message["Subject"] = _subject(path)
    message["From"] = config.sender
    message["To"] = config.recipient
    message.set_content("The daily intelligence report is attached.")
    message.add_attachment(report_text, subtype="plain", charset="utf-8", filename=path.name)
    try:
        with smtp_factory(config.host, config.port) as smtp:
            smtp.starttls()
            smtp.login(config.username, config.password)
            smtp.send_message(message)
    except (smtplib.SMTPException, OSError) as exc:
        raise EmailDeliveryError("Email delivery failed due to an SMTP connection or authentication error.") from exc


def send_execution_report_email(results: dict[str, object], environ: dict[str, str] | None = None, smtp_factory=smtplib.SMTP) -> str:
    """Send a concise report for one pipeline execution using configured SMTP."""
    config = _read_config(environ)
    message = EmailMessage()
    message["Subject"] = "News Intelligence Pipeline Execution Report"
    message["From"] = config.sender
    message["To"] = config.recipient
    lines = ["Python News Intelligence Pipeline Execution Report", f"Execution time: {datetime.now(timezone.utc).isoformat()}"]
    lines.extend(f"{key.replace('_', ' ').title()}: {value}" for key, value in results.items())
    message.set_content("\n".join(lines))
    try:
        with smtp_factory(config.host, config.port) as smtp:
            smtp.starttls()
            smtp.login(config.username, config.password)
            smtp.send_message(message)
    except (smtplib.SMTPException, OSError) as exc:
        raise EmailDeliveryError("Execution report email delivery failed due to an SMTP connection or authentication error.") from exc
    return "sent"
