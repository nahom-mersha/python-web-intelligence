"""Plain-text daily intelligence reports from the processed SQLite data."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from collections.abc import Mapping
from zoneinfo import ZoneInfo

from .database import connect, initialize

REPORT_TIMEZONE = "Europe/Berlin"


def _utc_bounds(report_date: date, timezone_name: str) -> tuple[str, str]:
    zone = ZoneInfo(timezone_name)
    start = datetime.combine(report_date, time.min, tzinfo=zone).astimezone(timezone.utc)
    end = datetime.combine(report_date + timedelta(days=1), time.min, tzinfo=zone).astimezone(timezone.utc)
    return start.isoformat(), end.isoformat()


def fetch_daily_articles(report_date: date | None = None, path=None, timezone_name: str = REPORT_TIMEZONE) -> list[dict[str, object]]:
    """Fetch articles first discovered on ``report_date`` in the report timezone."""
    selected_date = report_date or datetime.now(ZoneInfo(timezone_name)).date()
    start, end = _utc_bounds(selected_date, timezone_name)
    query = """
        WITH ranked_scores AS (
            SELECT s.*, ROW_NUMBER() OVER (
                PARTITION BY s.article_id ORDER BY s.score DESC, s.scored_at DESC
            ) AS row_number
            FROM article_scores AS s
        ), ranked_summaries AS (
            SELECT s.*, ROW_NUMBER() OVER (
                PARTITION BY s.article_id ORDER BY s.processed_at DESC, s.summary_id DESC
            ) AS row_number
            FROM article_summaries AS s
        ), categories AS (
            SELECT article_id, GROUP_CONCAT(category, ', ') AS category
            FROM article_classifications
            GROUP BY article_id
        )
        SELECT a.title, a.source, a.url, a.first_seen_at,
               c.category, rs.score, rs.explanation,
               rsum.summary, rsum.status AS summary_status
        FROM articles AS a
        LEFT JOIN categories AS c ON c.article_id = a.article_id
        LEFT JOIN ranked_scores AS rs ON rs.article_id = a.article_id AND rs.row_number = 1
        LEFT JOIN ranked_summaries AS rsum ON rsum.article_id = a.article_id AND rsum.row_number = 1
        WHERE a.first_seen_at >= ? AND a.first_seen_at < ?
        ORDER BY COALESCE(rs.score, -1) DESC, a.first_seen_at ASC, a.title ASC
    """
    with connect(path) as db:
        initialize(db)
        articles = [dict(row) for row in db.execute(query, (start, end))]
    for article in articles:
        if article["category"]:
            article["category"] = ", ".join(sorted(str(article["category"]).split(", ")))
    return articles


def build_daily_report(report_date: date | None = None, path=None, timezone_name: str = REPORT_TIMEZONE, source_failures: Mapping[str, str] | None = None) -> str:
    """Build a readable plain-text report without writing a file."""
    selected_date = report_date or datetime.now(ZoneInfo(timezone_name)).date()
    articles = fetch_daily_articles(selected_date, path, timezone_name)
    sources = Counter(str(article["source"]) for article in articles)
    categories = Counter(
        category.strip()
        for article in articles
        for category in str(article["category"] or "").split(",")
        if category.strip()
    )
    scored = [article for article in articles if article["score"] is not None]
    summaries = [article for article in articles if article["summary_status"]]
    lines = [
        "Python News Intelligence - Daily Report",
        f"Report date: {selected_date.isoformat()} ({timezone_name})",
        "=" * 72,
        f"Total newly discovered articles: {len(articles)}",
        "",
        "Articles by source",
        "------------------",
    ]
    if sources:
        lines.extend(f"- {source}: {count}" for source, count in sorted(sources.items()))
    else:
        lines.append("- None")
    lines.extend(["", "Articles by category", "--------------------"])
    if categories:
        lines.extend(f"- {category}: {count}" for category, count in sorted(categories.items()))
    else:
        lines.append("- None")
    lines.extend(["", "Highest-relevance articles", "--------------------------"])
    if not scored:
        lines.append("No scored articles.")
    for number, article in enumerate(scored, 1):
        lines.extend([
            f"{number}. {article['title']}",
            f"   Source: {article['source']} | Score: {article['score']} | Category: {article['category'] or 'Unclassified'}",
            f"   URL: {article['url']}",
            f"   Explanation: {article['explanation'] or 'No scoring explanation available.'}",
        ])
        if article["summary_status"] == "success" and article["summary"]:
            lines.append(f"   Summary: {article['summary']}")
        elif article["summary_status"]:
            lines.append(f"   Summary status: {article['summary_status']}")
        else:
            lines.append("   Summary: Not available.")
        lines.append("")
    lines.extend(["Summary status", "---------------"])
    if summaries:
        status_counts = Counter(str(article["summary_status"]) for article in summaries)
        lines.extend(f"- {status}: {count}" for status, count in sorted(status_counts.items()))
    else:
        lines.append("- No summaries recorded for these articles.")
    if source_failures:
        lines.extend(["", "SOURCE COVERAGE WARNING", "-----------------------", "This report is incomplete because one or more sources failed:"])
        lines.extend(f"- {source}: {detail}" for source, detail in sorted(source_failures.items()))
    if not articles:
        lines.extend(["", "No new articles were discovered on this date."])
    return "\n".join(lines).rstrip() + "\n"


def generate_daily_report(report_date: date | None = None, path=None, output_dir: str | Path = "reports", timezone_name: str = REPORT_TIMEZONE, source_failures: Mapping[str, str] | None = None) -> Path:
    """Build and save a dated daily report, returning its path."""
    selected_date = report_date or datetime.now(ZoneInfo(timezone_name)).date()
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    report_path = destination / f"daily_report_{selected_date.isoformat()}.txt"
    report_path.write_text(build_daily_report(selected_date, path, timezone_name, source_failures), encoding="utf-8")
    return report_path
