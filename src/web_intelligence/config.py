"""Central configuration for the crawler application."""

from __future__ import annotations

from datetime import timedelta
import os
from pathlib import Path
try:
    from dotenv import load_dotenv
except ImportError:  # Keep basic operation usable before optional setup is installed.
    def load_dotenv() -> bool:
        return False

load_dotenv()


SOURCE_URLS = {
    "spiegel": "https://www.spiegel.de",
    "yahoo": "https://finance.yahoo.com",
    "robot_report": "https://www.therobotreport.com/feed/",
    "automation_world": "https://www.automationworld.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D",
    "industryweek": "https://www.industryweek.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D",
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


def get_groq_api_key() -> str | None:
    return os.environ.get("GROQ_API_KEY") or None


def get_groq_model() -> str:
    return os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")
