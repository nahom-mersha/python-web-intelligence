"""Read-only data quality checks for the SQLite intelligence store."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from .database import connect

@dataclass(frozen=True)
class QualityCheck:
    name: str
    affected_records: int
    explanation: str

@dataclass(frozen=True)
class QualityReport:
    checks: tuple[QualityCheck, ...]
    status: str

def run_quality_checks(path=None) -> QualityReport:
    with connect(path) as db:
        queries = [
            ("missing_titles", "SELECT COUNT(*) FROM articles WHERE title IS NULL OR trim(title)=''", "Articles have missing or empty titles."),
            ("missing_urls", "SELECT COUNT(*) FROM articles WHERE url IS NULL OR trim(url)=''", "Articles have missing or empty URLs."),
            ("duplicate_urls", "SELECT COUNT(*) FROM (SELECT url FROM articles WHERE url IS NOT NULL AND trim(url)<>'' GROUP BY url HAVING COUNT(*)>1)", "URLs occur in more than one article record."),
            ("invalid_scores", "SELECT COUNT(*) FROM article_scores WHERE score IS NULL OR score < 0 OR score > 100", "Scores fall outside the 0–100 range."),
            ("missing_classifications", "SELECT COUNT(*) FROM articles a LEFT JOIN article_classifications c ON c.article_id=a.article_id WHERE c.article_id IS NULL", "Articles have no classification record."),
            ("empty_successful_summaries", "SELECT COUNT(*) FROM article_summaries WHERE status='success' AND (summary IS NULL OR trim(summary)='')", "Successful summaries contain no text."),
        ]
        checks = [QualityCheck(name, db.execute(sql).fetchone()[0], explanation) for name, sql, explanation in queries]
        invalid_timestamps = 0
        for row in db.execute("SELECT first_seen_at,last_seen_at FROM articles"):
            for value in row:
                try:
                    if not isinstance(value, str) or not value.strip(): raise ValueError
                    datetime.fromisoformat(value)
                except (TypeError, ValueError): invalid_timestamps += 1
        checks.append(QualityCheck("invalid_timestamps", invalid_timestamps, "Article timestamps are missing or invalid ISO-8601 values."))
    return QualityReport(tuple(checks), "pass" if all(c.affected_records == 0 for c in checks) else "fail")
