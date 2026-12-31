"""SQLite database foundation for analytics-ready article data."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from .models import ArticleRecord
from .summarization import SummaryResult, summarize_article

DEFAULT_DB_PATH = Path("data") / "web_intelligence.db"

class _Connection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback):
        result = super().__exit__(exc_type, exc_value, traceback)
        self.close()
        return result

SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
 article_id INTEGER PRIMARY KEY,
 source TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL,
 first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL,
 UNIQUE(source, url), CHECK(length(trim(source)) > 0), CHECK(length(trim(url)) > 0), CHECK(length(trim(title)) > 0)
);
CREATE TABLE IF NOT EXISTS article_classifications (
 article_id INTEGER NOT NULL REFERENCES articles(article_id) ON DELETE CASCADE,
 category TEXT NOT NULL, matched_keywords TEXT NOT NULL DEFAULT '[]', classified_at TEXT NOT NULL,
 PRIMARY KEY(article_id, category), CHECK(json_valid(matched_keywords))
);
CREATE TABLE IF NOT EXISTS article_scores (
 score_id INTEGER PRIMARY KEY, article_id INTEGER NOT NULL REFERENCES articles(article_id) ON DELETE CASCADE,
 score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100), explanation TEXT NOT NULL, scored_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS article_summaries (
 summary_id INTEGER PRIMARY KEY, article_id INTEGER NOT NULL REFERENCES articles(article_id) ON DELETE CASCADE,
 summary TEXT, model TEXT NOT NULL, processed_at TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('success','failed','skipped')), error TEXT
);
CREATE TABLE IF NOT EXISTS article_feedback (
 article_id INTEGER PRIMARY KEY REFERENCES articles(article_id) ON DELETE CASCADE,
 label TEXT NOT NULL CHECK(label IN ('relevant','irrelevant','skip')),
 created_at TEXT NOT NULL,
 relevance_score INTEGER CHECK(relevance_score IS NULL OR relevance_score BETWEEN 0 AND 100)
);
CREATE TABLE IF NOT EXISTS data_quality_issues (
 issue_id INTEGER PRIMARY KEY, article_id INTEGER REFERENCES articles(article_id) ON DELETE SET NULL,
 source TEXT, raw_url TEXT, raw_title TEXT, issue_type TEXT NOT NULL, details TEXT,
 detected_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS legacy_headlines (
 legacy_id INTEGER PRIMARY KEY, source TEXT NOT NULL, headline TEXT NOT NULL,
 UNIQUE(source, headline)
);
CREATE TABLE IF NOT EXISTS migration_runs (
 migration_id INTEGER PRIMARY KEY, source_path TEXT NOT NULL, started_at TEXT NOT NULL,
 completed_at TEXT, status TEXT NOT NULL CHECK(status IN ('running','success','failed')),
 details TEXT
);
CREATE TABLE IF NOT EXISTS latest_snapshots (
 source TEXT NOT NULL, snapshot_key TEXT NOT NULL, PRIMARY KEY(source, snapshot_key)
);
CREATE TABLE IF NOT EXISTS rate_limits (
 source TEXT PRIMARY KEY, retry_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_articles_source ON articles(source);
CREATE INDEX IF NOT EXISTS idx_articles_last_seen ON articles(last_seen_at);
CREATE INDEX IF NOT EXISTS idx_scores_article ON article_scores(article_id);
CREATE INDEX IF NOT EXISTS idx_scores_value ON article_scores(score DESC);
CREATE INDEX IF NOT EXISTS idx_summaries_article ON article_summaries(article_id);
CREATE INDEX IF NOT EXISTS idx_quality_type ON data_quality_issues(issue_type);
"""

def database_path(path: str | Path | None = None) -> Path:
    return Path(path or os.getenv("WEB_INTELLIGENCE_DB_PATH") or DEFAULT_DB_PATH)

def connect(path: str | Path | None = None) -> sqlite3.Connection:
    db_path = database_path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, factory=_Connection)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection

def initialize(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA)
    _migrate_feedback_schema(connection)
    connection.commit()


def _migrate_feedback_schema(connection: sqlite3.Connection) -> None:
    """Add optional scores and Skip support while preserving existing feedback."""
    table = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='article_feedback'"
    ).fetchone()
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(article_feedback)")}
    if table is None or "relevance_score" in columns and "'skip'" in table["sql"].lower():
        return

    connection.execute("SAVEPOINT feedback_schema_migration")
    try:
        connection.execute("""
            CREATE TABLE article_feedback_migration (
                article_id INTEGER PRIMARY KEY REFERENCES articles(article_id) ON DELETE CASCADE,
                label TEXT NOT NULL CHECK(label IN ('relevant','irrelevant','skip')),
                created_at TEXT NOT NULL,
                relevance_score INTEGER CHECK(relevance_score IS NULL OR relevance_score BETWEEN 0 AND 100)
            )
        """)
        score_expression = "relevance_score" if "relevance_score" in columns else "NULL"
        connection.execute(f"""
            INSERT INTO article_feedback_migration(article_id,label,created_at,relevance_score)
            SELECT article_id,label,created_at,{score_expression} FROM article_feedback
        """)
        connection.execute("DROP TABLE article_feedback")
        connection.execute("ALTER TABLE article_feedback_migration RENAME TO article_feedback")
    except Exception:
        connection.execute("ROLLBACK TO feedback_schema_migration")
        connection.execute("RELEASE feedback_schema_migration")
        raise
    else:
        connection.execute("RELEASE feedback_schema_migration")

def integrity_ok(connection: sqlite3.Connection) -> bool:
    return connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and not connection.execute("PRAGMA foreign_key_check").fetchall()

def json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

def pending_feedback(path: str | Path | None = None) -> list[sqlite3.Row]:
    """Return scored, classified articles that do not yet have feedback."""
    with connect(path) as db:
        initialize(db)
        return db.execute("""
            SELECT a.article_id, a.title, a.source, a.url,
                   GROUP_CONCAT(DISTINCT c.category) AS category,
                   (SELECT s.score FROM article_scores AS s
                    WHERE s.article_id = a.article_id
                    ORDER BY s.scored_at DESC, s.score_id DESC LIMIT 1) AS score
            FROM articles AS a
            JOIN article_classifications AS c ON c.article_id = a.article_id
            JOIN article_scores AS scored ON scored.article_id = a.article_id
            LEFT JOIN article_feedback AS f ON f.article_id = a.article_id
            WHERE f.article_id IS NULL
            GROUP BY a.article_id, a.title, a.source, a.url
            ORDER BY a.last_seen_at DESC, a.article_id
        """).fetchall()

def record_feedback(
    article_id: int,
    label: str,
    path: str | Path | None = None,
    relevance_score: int | None = None,
) -> None:
    """Record one categorical assessment and optional independent score."""
    if label not in {"relevant", "irrelevant", "skip"}:
        raise ValueError("Feedback label must be 'relevant', 'irrelevant', or 'skip'.")
    if relevance_score is not None and (
        isinstance(relevance_score, bool) or not isinstance(relevance_score, int) or not 0 <= relevance_score <= 100
    ):
        raise ValueError("Relevance score must be an integer between 0 and 100 or None.")
    now = datetime.now(timezone.utc).isoformat()
    with connect(path) as db:
        initialize(db)
        db.execute(
            "INSERT INTO article_feedback(article_id,label,created_at,relevance_score) VALUES(?,?,?,?)",
            (article_id, label, now, relevance_score),
        )

def feedback_article_details(article_id: int, path: str | Path | None = None) -> dict[str, Any] | None:
    """Return Explorer-style details for one article, or None if it does not exist."""
    with connect(path) as db:
        row = db.execute("""
            SELECT a.article_id, a.title, a.source, a.url,
                   (SELECT GROUP_CONCAT(category, ', ')
                    FROM (SELECT category FROM article_classifications
                          WHERE article_id = a.article_id ORDER BY category)) AS categories,
                   (SELECT score FROM article_scores
                    WHERE article_id = a.article_id
                    ORDER BY scored_at DESC, score_id DESC LIMIT 1) AS score,
                   (SELECT explanation FROM article_scores
                    WHERE article_id = a.article_id
                    ORDER BY scored_at DESC, score_id DESC LIMIT 1) AS score_explanation,
                   (SELECT summary FROM article_summaries
                    WHERE article_id = a.article_id
                    ORDER BY processed_at DESC, summary_id DESC LIMIT 1) AS summary,
                   (SELECT status FROM article_summaries
                    WHERE article_id = a.article_id
                    ORDER BY processed_at DESC, summary_id DESC LIMIT 1) AS summary_status,
                   (SELECT model FROM article_summaries
                    WHERE article_id = a.article_id
                    ORDER BY processed_at DESC, summary_id DESC LIMIT 1) AS summary_model,
                   (SELECT error FROM article_summaries
                    WHERE article_id = a.article_id
                    ORDER BY processed_at DESC, summary_id DESC LIMIT 1) AS summary_error
            FROM articles AS a
            WHERE a.article_id = ?
        """, (article_id,)).fetchone()
    if row is None:
        return None
    article = dict(row)
    article["categories"] = article.pop("categories").split(", ") if article["categories"] else []
    return article


def retry_failed_summary(article_id: int, path: str | Path | None = None) -> SummaryResult:
    """Retry one article's latest failed summary and append an attempt record."""
    with connect(path) as db:
        article_row = db.execute("SELECT source,url,title,first_seen_at,last_seen_at FROM articles WHERE article_id=?", (article_id,)).fetchone()
        if article_row is None:
            raise LookupError(f"Article {article_id} was not found.")
        latest = db.execute("SELECT status FROM article_summaries WHERE article_id=? ORDER BY processed_at DESC, summary_id DESC LIMIT 1", (article_id,)).fetchone()
        if latest is None or latest["status"] != "failed":
            raise ValueError("Only articles with a latest failed summary can be retried.")
        article = ArticleRecord(article_row["source"], article_row["url"], article_row["title"], article_row["first_seen_at"], article_row["last_seen_at"])

    result = summarize_article(article)
    with connect(path) as db:
        db.execute(
            "INSERT INTO article_summaries(article_id,summary,model,processed_at,status,error) VALUES(?,?,?,?,?,?)",
            (article_id, result.summary if result.success else None, result.model or "unknown",
             datetime.now(timezone.utc).isoformat(), "success" if result.success else "failed",
             None if result.success else (result.error or "summarization failed")[:500]),
        )
    return result

def explore_articles(
    search_text: str = "",
    source: str | None = None,
    category: str | None = None,
    score_range: tuple[int, int] | list[int] | None = None,
    feedback_status: str = "All",
    summary_status: str = "All articles",
    path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return one read-only Explorer row per article, with optional filters."""
    if not isinstance(search_text, str):
        raise TypeError("search_text must be a string.")
    for name, value in (("source", source), ("category", category)):
        if value is not None and not isinstance(value, str):
            raise TypeError(f"{name} must be a string or None.")
    if not isinstance(feedback_status, str) or feedback_status not in {"All", "Pending", "Relevant", "Irrelevant", "Skip"}:
        raise ValueError("feedback_status must be All, Pending, Relevant, Irrelevant, or Skip.")
    if not isinstance(summary_status, str) or summary_status not in {"All articles", "Successful", "Failed — needs retry", "Not tried"}:
        raise ValueError("summary_status must be All articles, Successful, Failed — needs retry, or Not tried.")
    if score_range is not None:
        if not isinstance(score_range, (tuple, list)) or len(score_range) != 2:
            raise ValueError("score_range must contain a minimum and maximum score.")
        minimum, maximum = score_range
        if any(isinstance(score, bool) or not isinstance(score, int) for score in score_range):
            raise ValueError("score_range values must be integers between 0 and 100.")
        if not 0 <= minimum <= maximum <= 100:
            raise ValueError("score_range must be ordered within 0 and 100.")

    conditions: list[str] = []
    parameters: list[object] = []
    if search_text:
        # instr() treats the search term literally, including '%' and '_'.
        conditions.append("instr(lower(a.title), lower(?)) > 0")
        parameters.append(search_text)
    if source is not None:
        conditions.append("a.source = ?")
        parameters.append(source)
    if category is not None:
        conditions.append("EXISTS (SELECT 1 FROM article_classifications AS selected_category WHERE selected_category.article_id = a.article_id AND selected_category.category = ?)")
        parameters.append(category)
    if score_range is not None:
        conditions.append("latest_scores.score BETWEEN ? AND ?")
        parameters.extend(score_range)
    if feedback_status == "Pending":
        conditions.append("f.article_id IS NULL")
    elif feedback_status in {"Relevant", "Irrelevant", "Skip"}:
        conditions.append("f.label = ?")
        parameters.append(feedback_status.lower())
    if summary_status == "Successful":
        conditions.append("latest_summaries.status = ?")
        parameters.append("success")
    elif summary_status == "Failed — needs retry":
        conditions.append("latest_summaries.status = ?")
        parameters.append("failed")
    elif summary_status == "Not tried":
        conditions.append("latest_summaries.article_id IS NULL")

    where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
    query = f"""
        WITH latest_scores AS (
            SELECT article_id, score, explanation,
                   ROW_NUMBER() OVER (
                       PARTITION BY article_id
                       ORDER BY scored_at DESC, score_id DESC
                   ) AS row_number
            FROM article_scores
        ), latest_summaries AS (
            SELECT article_id, summary, status, model, error,
                   ROW_NUMBER() OVER (
                       PARTITION BY article_id
                       ORDER BY processed_at DESC, summary_id DESC
                   ) AS row_number
            FROM article_summaries
        ), categories AS (
            SELECT article_id, GROUP_CONCAT(category, ', ') AS categories
            FROM (
                SELECT article_id, category
                FROM article_classifications
                ORDER BY article_id, category
            )
            GROUP BY article_id
        )
        SELECT a.article_id, a.title, a.source, a.url,
               categories.categories,
               latest_scores.score, latest_scores.explanation AS score_explanation,
               CASE WHEN f.article_id IS NULL THEN 'Pending' ELSE f.label END AS feedback_status,
               f.relevance_score AS human_relevance_score,
               latest_summaries.summary,
               latest_summaries.status AS summary_status,
               latest_summaries.model AS summary_model,
               latest_summaries.error AS summary_error
        FROM articles AS a
        LEFT JOIN categories ON categories.article_id = a.article_id
        LEFT JOIN latest_scores ON latest_scores.article_id = a.article_id AND latest_scores.row_number = 1
        LEFT JOIN latest_summaries ON latest_summaries.article_id = a.article_id AND latest_summaries.row_number = 1
        LEFT JOIN article_feedback AS f ON f.article_id = a.article_id
        {where_clause}
        ORDER BY a.last_seen_at DESC, a.article_id
    """
    with connect(path) as db:
        rows = db.execute(query, parameters).fetchall()
    articles = []
    for row in rows:
        article = dict(row)
        article["categories"] = article.pop("categories").split(", ") if article["categories"] else []
        articles.append(article)
    return articles

def persist_intelligence(classifications, scores, summaries, path: str | Path | None = None, articles=None) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with connect(path) as db:
        initialize(db); ids = {}
        all_articles = list(articles or [])
        all_articles.extend(result.article for result in classifications)
        for article in all_articles:
            row = db.execute("SELECT article_id FROM articles WHERE source=? AND url=?", (article.source, article.url)).fetchone()
            if row:
                article_id = row["article_id"]
                db.execute("UPDATE articles SET title=?, last_seen_at=? WHERE article_id=?", (article.title, article.last_seen_at, article_id))
            else:
                article_id = db.execute("INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)", (article.source, article.url, article.title, article.first_seen_at, article.last_seen_at)).lastrowid
            ids[article.url] = article_id
        for result in classifications:
            article = result.article
            article_id = ids[article.url]
            for category in result.categories:
                db.execute("INSERT INTO article_classifications(article_id,category,matched_keywords,classified_at) VALUES(?,?,?,?) ON CONFLICT(article_id,category) DO UPDATE SET matched_keywords=excluded.matched_keywords, classified_at=excluded.classified_at", (article_id, category, json_text((result.matched_keywords or {}).get(category, ())), now))
        for result in scores:
            article_id = ids.get(result.article.url)
            if article_id is not None and not db.execute("SELECT 1 FROM article_scores WHERE article_id=? AND score=? AND explanation=?", (article_id, result.score, result.explanation)).fetchone():
                db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)", (article_id, result.score, result.explanation, now))
        for result in summaries:
            article_id = ids.get(result.article_url)
            if article_id is None: continue
            status = "success" if result.success else "failed"
            summary = result.summary if result.success else None
            model = result.model or "unknown"
            if not db.execute("SELECT 1 FROM article_summaries WHERE article_id=? AND status=? AND summary IS ? AND model=?", (article_id, status, summary, model)).fetchone():
                db.execute("INSERT INTO article_summaries(article_id,summary,model,processed_at,status,error) VALUES(?,?,?,?,?,?)", (article_id, summary, model, now, status, None if result.success else (result.error or "summarization failed")[:500]))
