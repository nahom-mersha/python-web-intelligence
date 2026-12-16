"""Application entry point for one reliable crawl and ingestion cycle."""

from __future__ import annotations

import logging
from pathlib import Path

import crawler
from notifier import notify_user
import storage


DATA_PATH = Path(__file__).resolve().with_name("ourfile.json")


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def run() -> int:
    try:
        state = storage.load_storage(DATA_PATH, crawler.URLS.keys())
    except storage.StorageError as exc:
        logging.getLogger(__name__).error("storage_load_failed error=%s", exc)
        return 1
    batch = crawler.get_data(storage.ready_sources(state, crawler.URLS))
    if not batch.articles and not batch.rate_limits:
        logging.getLogger(__name__).warning("no_sources_crawled failures=%s", batch.failures)
        return 1 if batch.failures else 0

    new_records = storage.update_history(state, batch.articles)
    storage.apply_rate_limits(state, batch.rate_limits, batch.articles)
    try:
        storage.save_storage(DATA_PATH, state)
    except storage.StorageError as exc:
        logging.getLogger(__name__).error("storage_write_failed error=%s", exc)
        return 1
    notify_user({source: [record.title for record in records] for source, records in new_records.items()})
    if batch.failures:
        logging.getLogger(__name__).warning("partial_crawl_failure failures=%s", batch.failures)
        return 1
    return 0


def main() -> int:
    configure_logging()
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
