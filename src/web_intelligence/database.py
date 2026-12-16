"""SQLite database foundation for analytics-ready article data."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path("data") / "web_intelligence.db"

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
    connection = sqlite3.connect(db_path)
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
