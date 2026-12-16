"""Central configuration for the crawler application."""

from __future__ import annotations

from datetime import timedelta
import os
from pathlib import Path


SOURCE_URLS = {
    "spiegel": "https://www.spiegel.de",
    "yahoo": "https://finance.yahoo.com",
}
REQUEST_TIMEOUT = (5, 20)
USER_AGENT = "PythonWebIntelligence/1.0 (+educational project)"
MINIMUM_RATE_LIMIT_COOLDOWN = timedelta(minutes=15)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LEGACY_STATE_PATH = PROJECT_ROOT / "ourfile.json"


def get_state_path() -> Path:
    """Return the configurable state path, preserving the legacy default."""
    configured_path = os.environ.get("WEB_INTELLIGENCE_STATE_PATH")
    return Path(configured_path).expanduser() if configured_path else LEGACY_STATE_PATH
