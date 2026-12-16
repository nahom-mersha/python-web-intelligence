"""Command-line orchestration for one crawl and ingestion cycle."""
from __future__ import annotations
import argparse
import logging
import sqlite3
from collections.abc import Iterable
from . import crawler, storage
from .classification import classify_articles
from .config import SOURCE_URLS, get_state_path
from .filtering import filter_articles
from .notifier import notify_user
from .scoring import ScoringResult, score_articles
from .summarization import SummaryResult, summarize_scored_articles
from .database import persist_intelligence
from .analytics import reports
from .quality import run_quality_checks
from .export import export_all
LOGGER = logging.getLogger(__name__)
def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
def process_records(records: Iterable[object], summary_limit: int | None = None) -> tuple[dict[str, list[str]], list[ScoringResult], list[SummaryResult]]:
    records_by_source: dict[str, list[object]] = {}
    for record in records: records_by_source.setdefault(getattr(record, "source", "unknown"), []).append(record)
    filtered: dict[str, list[str]] = {}
    scored: list[ScoringResult] = []
    classifications = []
    for source, source_records in records_by_source.items():
        filter_results = filter_articles(source_records)
        relevant = [result.article for result in filter_results if result.relevant]
        filtered[source] = [article.title for article in relevant]
        source_classifications = classify_articles(relevant)
        classifications.extend(source_classifications)
        scored.extend(score_articles(source_classifications))
        LOGGER.info("content_filter source=%s total=%d accepted=%d rejected=%d", source, len(filter_results), len(relevant), len(filter_results) - len(relevant))
    scored.sort(key=lambda result: result.score, reverse=True)
    for result in scored: LOGGER.info("article=%s score=%s explanation=%s", result.article.url, result.score, result.explanation)
    selected = scored if summary_limit is None else scored[:max(0, summary_limit)]
    summaries = summarize_scored_articles(selected)
    for summary in summaries:
        if summary.success: LOGGER.info("article=%s summary_model=%s summary=%s", summary.article_url, summary.model, summary.summary)
    persist_intelligence(classifications, scored, summaries, articles=list(records))
    return filtered, scored, summaries
def run(reprocess_existing: bool = False, summary_limit: int = 5, analytics: bool = False, quality: bool = False, export: bool = False) -> int:
    if analytics:
        import pprint
        try:
            pprint.pprint(reports())
            return 0
        except sqlite3.Error as exc:
            LOGGER.error("analytics_failed error=%s", exc)
            return 1
    if quality:
        try:
            report = run_quality_checks()
            print(f"Data quality: {report.status}")
            for check in report.checks:
                print(f"- {check.name}: {check.affected_records} ({check.explanation})")
        except sqlite3.Error as exc:
            LOGGER.error("quality_failed error=%s", exc)
            return 1
        return 0
    if export:
        try:
            for name, (path, count) in export_all().items(): print(f"{name}: {path} ({count} rows)")
        except sqlite3.Error as exc:
            LOGGER.error("export_failed error=%s", exc)
            return 1
        return 0
    state_path = get_state_path()
    try: state = storage.load_storage(state_path, SOURCE_URLS.keys())
    except storage.StorageError as exc:
        LOGGER.error("storage_load_failed error=%s", exc); return 1
    batch = crawler.get_data(storage.ready_sources(state, SOURCE_URLS))
    if not batch.articles and not batch.rate_limits and not reprocess_existing:
        LOGGER.warning("no_sources_crawled failures=%s", batch.failures); return 1 if batch.failures else 0
    new_records: dict[str, list[object]] = {}
    if batch.articles: new_records = storage.update_history(state, batch.articles)
    storage.apply_rate_limits(state, batch.rate_limits, batch.articles)
    if batch.articles or batch.rate_limits:
        try: storage.save_storage(state_path, state)
        except storage.StorageError as exc: LOGGER.error("storage_write_failed error=%s", exc); return 1
    records_to_process = ([record for records in state.articles.values() for record in records] if reprocess_existing else [record for records in new_records.values() for record in records])
    try:
        filtered, _, _ = process_records(records_to_process, summary_limit if reprocess_existing else None)
    except sqlite3.Error as exc:
        LOGGER.error("sqlite_persistence_failed records=%d error=%s", len(records_to_process), exc)
        return 1
    if not reprocess_existing: notify_user(filtered)
    if batch.failures: LOGGER.warning("partial_crawl_failure failures=%s", batch.failures); return 1
    return 0
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Crawl and analyze news articles.")
    parser.add_argument("--reprocess-existing", action="store_true", help="Analyze stored articles even when they are not new.")
    parser.add_argument("--summary-limit", type=int, default=5, help="Maximum summaries in reprocessing mode (default: 5).")
    parser.add_argument("--analytics", action="store_true", help="Display SQLite analytics reports without crawling.")
    parser.add_argument("--quality", action="store_true", help="Run SQLite data quality checks without crawling.")
    parser.add_argument("--export", action="store_true", help="Export SQLite data to CSV without crawling.")
    args = parser.parse_args(argv)
    if args.summary_limit < 0: parser.error("--summary-limit must be zero or greater")
    configure_logging(); return run(args.reprocess_existing, args.summary_limit, args.analytics, args.quality, args.export)
