"""Human-readable presentation for structured pipeline execution results."""

from __future__ import annotations

from datetime import datetime
import re
from zoneinfo import ZoneInfo


def status_label(status: int) -> str:
    return {0: "Completed", 2: "Partially completed", 1: "Failed"}.get(status, "Failed")


def status_style(status: int) -> str:
    return {0: "success", 2: "warning", 1: "error"}.get(status, "error")


def collection_message(status: int, errors: tuple[tuple[str, str], ...]) -> str | None:
    details = " ".join(message for _source, message in errors)
    if "HTTP 429" not in details:
        return None
    match = re.search(r"cooldown until (\S+)", details)
    message = "Collection partially completed because an external service temporarily rate-limited requests."
    if match:
        try:
            until = datetime.fromisoformat(match.group(1)).astimezone(ZoneInfo("Europe/Berlin"))
            message += f" You can retry after {until:%H:%M %Z on %d %B %Y}."
        except ValueError:
            pass
    message += " Other pipeline stages may still have completed."
    return message
