"""Command-line orchestration for one crawl and ingestion cycle."""
from __future__ import annotations
import logging
from . import crawler, storage
from .config import SOURCE_URLS, get_state_path
from .filtering import filter_articles
from .classification import classify_articles
from .scoring import score_articles
from .summarization import summarize_scored_articles
from .notifier import notify_user
def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
def run() -> int:
    state_path = get_state_path()
    try:
        state = storage.load_storage(state_path, SOURCE_URLS.keys())
    except storage.StorageError as exc:
        logging.getLogger(__name__).error("storage_load_failed error=%s", exc)
        return 1
    batch = crawler.get_data(storage.ready_sources(state, SOURCE_URLS))
    if not batch.articles and not batch.rate_limits:
        logging.getLogger(__name__).warning("no_sources_crawled failures=%s", batch.failures)
        return 1 if batch.failures else 0
    new_records = storage.update_history(state, batch.articles)
    storage.apply_rate_limits(state, batch.rate_limits, batch.articles)
    try:
        storage.save_storage(state_path, state)
    except storage.StorageError as exc:
        logging.getLogger(__name__).error("storage_write_failed error=%s", exc)
        return 1
    filtered = {
        source: [result.article.title for result in filter_articles(records) if result.relevant]
        for source, records in new_records.items()
    }
    for source, records in new_records.items():
        relevant_records = [result.article for result in filter_articles(records) if result.relevant]
        scored = score_articles(classify_articles(relevant_records))
        for result in scored:
            logging.getLogger(__name__).info(
                "source=%s article=%s score=%s explanation=%s",
                source, result.article.url, result.score, result.explanation,
            )
        for summary in summarize_scored_articles(scored):
            if summary.success:
                logging.getLogger(__name__).info("article=%s summary_model=%s summary=%s", summary.article_url, summary.model, summary.summary)
    notify_user(filtered)
    if batch.failures:
        logging.getLogger(__name__).warning("partial_crawl_failure failures=%s", batch.failures)
        return 1
    return 0
def main() -> int:
    configure_logging()
    return run()
