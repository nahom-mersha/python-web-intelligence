"""Command-line orchestration for one crawl and ingestion cycle."""
from __future__ import annotations
import argparse
import logging
import sqlite3
import sys
import textwrap
from dataclasses import dataclass
from collections.abc import Iterable
from collections.abc import Callable
from . import crawler, storage
from .classification import classify_articles
from .config import SOURCE_URLS, get_state_path
from .filtering import filter_articles
from .notifier import notify_user
from .scoring import ScoringResult, score_articles
from .summarization import SummaryResult, summarize_scored_articles
from .database import persist_intelligence, pending_feedback, record_feedback
from .analytics import reports
from .quality import run_quality_checks
from .export import export_all
from .reporting import generate_daily_report
from .email_delivery import EmailDeliveryError, send_report_email
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class PipelineRunResult:
    status: int
    discovered: int
    new_articles: int
    duplicates: int
    selected_for_summary: int
    successful_summaries: int
    failed_summaries: int
    skipped_summaries: int
    stages: tuple[tuple[str, str], ...] = ()
    email_status: str = "not requested"
    error: str | None = None
    source_failures: tuple[tuple[str, str], ...] = ()
    failed_stage: str | None = None


class PipelineStageError(RuntimeError):
    def __init__(self, stage: str, cause: Exception) -> None:
        self.stage = stage
        self.cause = cause
        super().__init__(f"{stage}: {cause}")

_WIDTH = 110

def _section(title: str) -> None:
    print(f"\n{'=' * _WIDTH}\n{title}\n{'=' * _WIDTH}")

def _table(headers: list[str], rows: list[list[object]], widths: list[int] | None = None) -> None:
    if not rows:
        print("(none)")
        return
    widths = widths or [max(len(str(headers[i])), *(len(str(row[i])) for row in rows)) for i in range(len(headers))]
    widths = [min(width, 70 if i == 0 else width) for i, width in enumerate(widths)]
    print(" | ".join(str(header).ljust(widths[i]) for i, header in enumerate(headers)))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        wrapped = [textwrap.wrap(str(value), width=max(1, widths[i])) or [""] for i, value in enumerate(row)]
        for line in range(max(map(len, wrapped))):
            print(" | ".join((wrapped[i][line] if line < len(wrapped[i]) else "").ljust(widths[i]) for i in range(len(headers))))

def _category(result: ScoringResult) -> str:
    categories = [factor.removeprefix("category=").split(" (+", 1)[0] for factor in result.matched_factors if factor.startswith("category=")]
    return ", ".join(categories) or "Unclassified"

def _summary_status(summary: SummaryResult) -> str:
    if summary.success:
        return "SUCCESS"
    error = (summary.error or "").casefold()
    return "SKIPPED" if any(term in error for term in ("insufficient", "access", "boilerplate", "malformed article")) else "FAILED"

def _feedback_mode() -> int:
    """Collect one-time labels for pending classified and scored articles."""
    try:
        while True:
            articles = pending_feedback()
            _section("ARTICLE FEEDBACK")
            if not articles:
                print("No unreviewed classified and scored articles are available.")
                return 0
            _table(["No.", "Title", "Source", "Category", "Score"], [
                [index, article["title"], article["source"], article["category"], article["score"]]
                for index, article in enumerate(articles, 1)
            ], [5, 48, 16, 28, 8])
            selection = input("Select an article number, or q to quit: ").strip().casefold()
            if selection in {"q", "quit"}:
                return 0
            try:
                selected = int(selection)
                if not 1 <= selected <= len(articles):
                    raise ValueError
            except ValueError:
                print("Enter a listed article number or q to quit.")
                continue
            article = articles[selected - 1]
            decision = input("Feedback: [r]elevant, [i]rrelevant, [s]kip, [q]uit: ").strip().casefold()
            if decision in {"q", "quit"}:
                return 0
            if decision in {"s", "skip"}:
                print("Skipped; no feedback was recorded.")
                continue
            labels = {"r": "relevant", "relevant": "relevant", "i": "irrelevant", "irrelevant": "irrelevant"}
            if decision not in labels:
                print("Enter r, i, s, or q.")
                continue
            record_feedback(article["article_id"], labels[decision])
            print(f"Recorded {labels[decision]} feedback for article {article['article_id']}.")
    except sqlite3.Error as exc:
        LOGGER.error("feedback_database_failed error=%s", exc)
        return 1

def configure_unicode_output() -> None:
    """Use UTF-8 for console and redirected output, including on Windows."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="strict")

def configure_logging() -> None:
    configure_unicode_output()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
def process_records(records: Iterable[object], summary_limit: int | None = None, new_article_summary_limit: int | None = None, progress: Callable[[str, str], None] | None = None) -> tuple[dict[str, list[str]], list[ScoringResult], list[SummaryResult]]:
    records_by_source: dict[str, list[object]] = {}
    for record in records: records_by_source.setdefault(getattr(record, "source", "unknown"), []).append(record)
    filtered: dict[str, list[str]] = {}
    scored: list[ScoringResult] = []
    classifications = []
    if progress:
        progress("classification", "running")
    for source, source_records in records_by_source.items():
        filter_results = filter_articles(source_records)
        relevant = [result.article for result in filter_results if result.relevant]
        filtered[source] = [article.title for article in relevant]
        try:
            source_classifications = classify_articles(relevant)
        except Exception as exc:
            raise PipelineStageError("classification", exc) from exc
        classifications.extend(source_classifications)
        LOGGER.info("content_filter source=%s total=%d accepted=%d rejected=%d", source, len(filter_results), len(relevant), len(filter_results) - len(relevant))
    if progress:
        progress("classification", "completed")
        progress("scoring_and_ranking", "running")
    # Classification results are scored together, then ranked by the existing score order.
    try:
        scored = score_articles(classifications)
    except Exception as exc:
        raise PipelineStageError("scoring_and_ranking", exc) from exc
    _section("FILTERING")
    filter_rows = [[source, len(source_records), len(filtered[source]), len(source_records) - len(filtered[source])] for source, source_records in records_by_source.items()]
    _table(["Source", "Total", "Accepted", "Rejected"], filter_rows, [18, 10, 10, 10])
    _table(["Total", "Accepted", "Rejected"], [[len(records), sum(len(items) for items in filtered.values()), len(records) - sum(len(items) for items in filtered.values())]], [10, 10, 10])
    scored.sort(key=lambda result: result.score, reverse=True)
    for result in scored: LOGGER.info("article=%s score=%s explanation=%s", result.article.url, result.score, result.explanation)
    _section("RELEVANCE SCORING")
    _table(["Article title", "Score", "Classification / category"], [[result.article.title, result.score, _category(result)] for result in scored], [58, 8, 32])
    if progress:
        progress("scoring_and_ranking", "completed")
    selected_limit = new_article_summary_limit if new_article_summary_limit is not None else summary_limit
    selected = scored if selected_limit is None else scored[:max(0, selected_limit)]
    _section("AI SUMMARISATION")
    print(f"Selected for summarisation: {len(selected)}")
    if progress:
        progress("summarization", "running" if selected else "skipped")
    try:
        summaries = summarize_scored_articles(selected)
    except Exception as exc:
        raise PipelineStageError("summarization", exc) from exc
    if progress:
        progress("summarization", "completed" if selected else "skipped")
    for summary in summaries:
        if summary.success: LOGGER.info("article=%s summary_model=%s summary=%s", summary.article_url, summary.model, summary.summary)
    summary_rows = []
    for summary in summaries:
        article = next((result.article for result in selected if result.article.url == summary.article_url), None)
        summary_rows.append([getattr(article, "title", summary.article_url), _summary_status(summary), summary.model, summary.summary or summary.error or "-"])
    _table(["Article title", "Status", "Model", "Summary / detail"], summary_rows, [38, 12, 24, 28])
    counts = {status: sum(_summary_status(summary) == status for summary in summaries) for status in ("SUCCESS", "FAILED", "SKIPPED")}
    print(f"Successful: {counts['SUCCESS']}  Failed: {counts['FAILED']}  Skipped (content validation): {counts['SKIPPED']}")
    if progress:
        progress("database_update", "running")
    try:
        persist_intelligence(classifications, scored, summaries, articles=list(records))
    except Exception as exc:
        raise PipelineStageError("database_update", exc) from exc
    if progress:
        progress("database_update", "completed")
    print(f"Database processing: persisted {len(records)} articles, {len(classifications)} classifications, {len(scored)} scores, {len(summaries)} summaries.")
    return filtered, scored, summaries
def run_pipeline(reprocess_existing: bool = False, summary_limit: int = 5,
                 new_article_summary_limit: int | None = None,
                 send_execution_email: bool = False,
                 progress: Callable[[str, str], None] | None = None) -> PipelineRunResult:
    """Shared CLI/dashboard orchestration with optional stage progress callback."""
    stages: list[tuple[str, str]] = []
    def stage(name: str, outcome: str = "completed") -> None:
        stages.append((name, outcome))
        if progress:
            progress(name, outcome)

    state_path = get_state_path()
    discovered = new_count = duplicates = selected_count = 0
    summaries: list[SummaryResult] = []
    email_status = "not requested"
    try: state = storage.load_storage(state_path, SOURCE_URLS.keys())
    except storage.StorageError as exc:
        LOGGER.exception("storage_load_failed")
        return PipelineRunResult(1, 0, 0, 0, 0, 0, 0, 0, (("storage", "failed"),), error=str(exc))
    stage("storage_loaded")
    try:
        stage("collection", "running")
        batch = crawler.get_data(storage.ready_sources(state, SOURCE_URLS))
    except Exception:
        LOGGER.exception("pipeline_crawl_failed_unexpectedly")
        stage("collection", "failed")
        return PipelineRunResult(1, 0, 0, 0, 0, 0, 0, 0, tuple(stages), error="Article collection failed.")
    discovered = sum(len(records) for records in batch.articles.values())
    stage("collection", "partial" if batch.failures else "completed")
    _section("CRAWLING")
    crawl_rows = []
    for source in SOURCE_URLS:
        if source in batch.rate_limits:
            status, detail = "RATE-LIMITED", batch.rate_limits[source]
        elif source in batch.failures:
            status, detail = "FAILED", batch.failures[source]
        else:
            status, detail = "SUCCESS", ""
        crawl_rows.append([source, len(batch.articles.get(source, [])), status, detail])
    _table(["Source", "Extracted", "Status", "Details"], crawl_rows, [18, 12, 16, 54])
    if not batch.articles and not batch.rate_limits and not reprocess_existing:
        LOGGER.warning("no_sources_crawled failures=%s", batch.failures)
        status = 1 if batch.failures else 0
        return PipelineRunResult(status, discovered, 0, 0, 0, 0, 0, 0, tuple(stages), "not requested", "; ".join(batch.failures.values()) or None)
    new_records: dict[str, list[object]] = {}
    try:
        stage("new_article_identification", "running")
        if batch.articles: new_records = storage.update_history(state, batch.articles)
        new_count = sum(len(records) for records in new_records.values())
        duplicates = discovered - new_count
        storage.apply_rate_limits(state, batch.rate_limits, batch.articles)
        stage("new_article_identification")
    except Exception:
        LOGGER.exception("pipeline_storage_update_failed")
        stage("deduplication", "failed")
        return PipelineRunResult(1, discovered, 0, discovered, 0, 0, 0, 0, tuple(stages), error="New-article identification failed.")
    if batch.articles or batch.rate_limits:
        try: storage.save_storage(state_path, state)
        except storage.StorageError as exc:
            LOGGER.exception("storage_write_failed")
            stage("database_update", "failed")
            return PipelineRunResult(1, discovered, new_count, duplicates, 0, 0, 0, 0, tuple(stages), error=str(exc))
    stage("storage_update")
    records_to_process = ([record for records in state.articles.values() for record in records] if reprocess_existing else [record for records in new_records.values() for record in records])
    try:
        filtered, scored, summaries = process_records(
            records_to_process,
            summary_limit if reprocess_existing else None,
            None if reprocess_existing else new_article_summary_limit,
            progress=stage,
        )
        selected_count = len(scored) if (summary_limit if reprocess_existing else new_article_summary_limit) is None else min(len(scored), summary_limit if reprocess_existing else new_article_summary_limit or 0)
    except PipelineStageError as exc:
        LOGGER.exception("pipeline_stage_failed stage=%s", exc.stage)
        stage(exc.stage, "failed")
        return PipelineRunResult(1, discovered, new_count, duplicates, selected_count, 0, 0, 0,
                                 tuple(stages), error=str(exc), failed_stage=exc.stage)
    except sqlite3.Error as exc:
        LOGGER.error("sqlite_persistence_failed records=%d error=%s", len(records_to_process), exc)
        stage("processing", "failed")
        return PipelineRunResult(1, discovered, new_count, duplicates, selected_count, 0, 0, 0, tuple(stages), error=str(exc), failed_stage="processing")
    except Exception:
        LOGGER.exception("pipeline_processing_failed_unexpectedly records=%d", len(records_to_process))
        stage("processing", "failed")
        return PipelineRunResult(1, discovered, new_count, duplicates, selected_count, 0, 0, 0, tuple(stages), error="Unexpected pipeline processing failure.", failed_stage="processing")
    if not reprocess_existing:
        _section("NEW HEADLINE NOTIFICATIONS")
        notify_user(filtered)
    status = 0
    if batch.failures:
        LOGGER.warning("partial_crawl_failure failures=%s", batch.failures)
        _section("WARNINGS")
        for source, failure in batch.failures.items(): print(f"{source}: {failure}")
        status = 2 if any(batch.articles.get(source) for source in batch.articles) else 1
    if send_execution_email:
        stage("execution_report_email", "running")
        try:
            from .email_delivery import send_execution_report_email
            email_status = send_execution_report_email({
                "status": status, "discovered": discovered, "new_articles": new_count,
                "duplicates": duplicates, "summary_limit": new_article_summary_limit,
                "selected_for_summary": selected_count,
                "successful_summaries": sum(item.success for item in summaries),
                "failed_summaries": sum(not item.success and _summary_status(item) == "FAILED" for item in summaries),
                "skipped_summaries": sum(_summary_status(item) == "SKIPPED" for item in summaries),
                "errors": "; ".join(batch.failures.values()) or "None",
            })
            stage("execution_report_email")
        except EmailDeliveryError as exc:
            LOGGER.exception("dashboard_execution_email_failed")
            email_status = f"failed: {exc}"
            stage("execution_report_email", "failed")
    count = lambda result_status: sum(not item.success and _summary_status(item) == result_status for item in summaries)
    return PipelineRunResult(status, discovered, new_count, duplicates, selected_count,
                             sum(item.success for item in summaries), count("FAILED"), count("SKIPPED"),
                             tuple(stages), email_status,
                             "; ".join(batch.failures.values()) or None,
                             tuple(batch.failures.items()))


def _run_pipeline(reprocess_existing: bool = False, summary_limit: int = 5,
                  failure_output: dict[str, str] | None = None,
                  new_article_summary_limit: int | None = None) -> int:
    result = run_pipeline(reprocess_existing, summary_limit, new_article_summary_limit)
    if failure_output is not None:
        failure_output.update(dict(result.source_failures))
        if result.error and not result.source_failures:
            failure_output["pipeline"] = result.error
    return result.status


def run_dashboard_pipeline(summary_limit: int, send_execution_email: bool = False,
                           progress: Callable[[str, str], None] | None = None) -> PipelineRunResult:
    """Run the shared pipeline orchestration for a dashboard request."""
    if isinstance(summary_limit, bool) or not isinstance(summary_limit, int) or summary_limit < 0:
        raise ValueError("Maximum summaries must be a non-negative integer.")
    return run_pipeline(new_article_summary_limit=summary_limit,
                        send_execution_email=send_execution_email, progress=progress)

def run(reprocess_existing: bool = False, summary_limit: int = 5, analytics: bool = False, quality: bool = False, export: bool = False, daily_report: bool = False, send_email: bool = False, run_daily_report: bool = False) -> int:
    if run_daily_report:
        failures: dict[str, str] = {}
        pipeline_status = _run_pipeline(reprocess_existing, summary_limit, failures)
        if pipeline_status not in (0, 2):
            return pipeline_status
        try:
            report_path = generate_daily_report(source_failures=failures or None)
            print(f"Daily report written to: {report_path}")
            if send_email:
                send_report_email(report_path)
                print("Daily report email sent successfully.")
            return pipeline_status
        except (EmailDeliveryError, OSError, sqlite3.Error) as exc:
            LOGGER.error("daily_report_failed error=%s", exc)
        return PipelineRunResult(1, discovered, new_count, duplicates, 0, 0, 0, 0, tuple(stages), error="Pipeline state update failed.")
    if daily_report:
        try:
            report_path = generate_daily_report()
            print(f"Daily report written to: {report_path}")
            if send_email:
                send_report_email(report_path)
                print("Daily report email sent successfully.")
            return 0
        except (EmailDeliveryError, OSError, sqlite3.Error) as exc:
            LOGGER.error("daily_report_failed error=%s", exc)
            return 1
    if analytics:
        try:
            data = reports(); _section("DATABASE ANALYTICS")
            for name, rows in data.items():
                print(f"\n{name.replace('_', ' ').title()}")
                _table(list(rows[0]), [[row.get(key, "") for key in rows[0]] for row in rows]) if rows and isinstance(rows[0], dict) else print(rows)
            return 0
        except sqlite3.Error as exc:
            LOGGER.error("analytics_failed error=%s", exc); return 1
    if quality:
        try:
            report = run_quality_checks(); _section("DATA QUALITY")
            print(f"Overall status: {report.status.upper()}")
            _table(["Check", "Affected", "Explanation"], [[check.name, check.affected_records, check.explanation] for check in report.checks], [28, 12, 64])
            return 0
        except sqlite3.Error as exc:
            LOGGER.error("quality_failed error=%s", exc); return 1
    if export:
        try:
            _section("EXPORTS")
            _table(["Dataset", "Path", "Rows"], [[name, path, count] for name, (path, count) in export_all().items()], [24, 64, 10])
            return 0
        except sqlite3.Error as exc:
            LOGGER.error("export_failed error=%s", exc); return 1
    return _run_pipeline(reprocess_existing, summary_limit)

def main(argv: list[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description="Crawl and analyze news articles.")
    parser.add_argument("--reprocess-existing", action="store_true", help="Analyze stored articles even when they are not new.")
    parser.add_argument("--summary-limit", type=int, default=5, help="Maximum summaries in reprocessing mode (default: 5).")
    parser.add_argument("--analytics", action="store_true", help="Display SQLite analytics reports without crawling.")
    parser.add_argument("--quality", action="store_true", help="Run SQLite data quality checks without crawling.")
    parser.add_argument("--export", action="store_true", help="Export SQLite data to CSV without crawling.")
    parser.add_argument("--daily-report", action="store_true", help="Generate a daily report from SQLite without crawling.")
    parser.add_argument("--send-email", action="store_true", help="Email the report; requires --daily-report or --run-daily-report.")
    parser.add_argument("--run-daily-report", action="store_true", help="Run the pipeline once, then generate a daily report.")
    parser.add_argument("--feedback", action="store_true", help="Collect relevance feedback for stored articles without crawling.")
    args = parser.parse_args(argv)
    if args.summary_limit < 0: parser.error("--summary-limit must be zero or greater")
    if args.run_daily_report and args.daily_report:
        parser.error("--run-daily-report cannot be combined with --daily-report")
    if args.run_daily_report and any((args.analytics, args.quality, args.export)):
        parser.error("--run-daily-report cannot be combined with --analytics, --quality, or --export")
    if args.send_email and not (args.daily_report or args.run_daily_report):
        parser.error("--send-email requires --daily-report or --run-daily-report")
    if args.feedback and any((args.reprocess_existing, args.analytics, args.quality, args.export, args.daily_report, args.send_email, args.run_daily_report)):
        parser.error("--feedback cannot be combined with other operating modes")
    if args.feedback and any(value == "--summary-limit" or value.startswith("--summary-limit=") for value in raw_args):
        parser.error("--feedback cannot be combined with --summary-limit")
    if args.feedback:
        configure_logging()
        return _feedback_mode()
    configure_logging(); return run(args.reprocess_existing, args.summary_limit, args.analytics, args.quality, args.export, args.daily_report, args.send_email, args.run_daily_report)
