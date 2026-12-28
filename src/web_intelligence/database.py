"""SQLite database foundation for analytics-ready article data."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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
 label TEXT NOT NULL CHECK(label IN ('relevant','irrelevant')),
 created_at TEXT NOT NULL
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
    connection.commit()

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

def record_feedback(article_id: int, label: str, path: str | Path | None = None) -> None:
    """Record one feedback label. Duplicate labels raise sqlite3.IntegrityError."""
    if label not in {"relevant", "irrelevant"}:
        raise ValueError("Feedback label must be 'relevant' or 'irrelevant'.")
    now = datetime.now(timezone.utc).isoformat()
    with connect(path) as db:
        initialize(db)
        db.execute("INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)", (article_id, label, now))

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
