"""User-facing notification output."""
from __future__ import annotations
from collections.abc import Mapping, Sequence
import logging
LOGGER = logging.getLogger(__name__)
def notify_user(new_headlines: Mapping[str, Sequence[str]]) -> None:
    found = False
    for source, headlines in new_headlines.items():
        for headline in headlines:
            found = True
            print(f"NEW [{source}]: {headline}")
            LOGGER.info("source=%s new_headline=%r", source, headline)
    if not found:
        print("No new relevant headlines.")
