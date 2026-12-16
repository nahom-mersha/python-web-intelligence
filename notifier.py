"""User-facing notification output."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import logging


LOGGER = logging.getLogger(__name__)


def notify_user(new_headlines: Mapping[str, Sequence[str]]) -> None:
    """Print only newly discovered headlines, grouped by source."""
    for source, headlines in new_headlines.items():
        for headline in headlines:
            print(f"NEW [{source}]: {headline}")
            LOGGER.info("source=%s new_headline=%r", source, headline)
