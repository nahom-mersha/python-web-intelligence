"""Safe, repeatable migration from JSON storage to SQLite."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from typing import Any

from .database import connect, database_path, initialize, integrity_ok, json_text
from .models import normalize_url

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def migrate_json(json_path: str | Path, db_path: str | Path | None = None) -> Path:
    source = Path(json_path)
    target = database_path(db_path)
    with source.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict) or payload.get("schema_version") != 2:
        raise ValueError("Only storage schema version 2 can be migrated")
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    os.close(fd)
    temp = Path(temp_name)
    try:
        db = connect(temp)
        with db:
            initialize(db)
            started = _now()
            run = db.execute("INSERT INTO migration_runs(source_path,started_at,status) VALUES(?,?,?)", (str(source), started, "running")).lastrowid
            articles = payload.get("articles", {})
            for source_name, records in articles.items() if isinstance(articles, dict) else []:
                if not isinstance(records, list):
                    db.execute("INSERT INTO data_quality_issues(source,issue_type,details,detected_at) VALUES(?,?,?,?)", (str(source_name), "malformed_section", "articles is not a list", started)); continue
                seen: set[tuple[str, str]] = set()
                for record in records:
                    if not isinstance(record, dict) or not all(isinstance(record.get(k), str) and record[k] for k in ("url", "title", "first_seen_at", "last_seen_at")):
                        db.execute("INSERT INTO data_quality_issues(source,issue_type,details,detected_at) VALUES(?,?,?,?)", (str(source_name), "malformed_record", json_text(record), started)); continue
                    url = normalize_url(record["url"])
                    key = (str(source_name), url)
                    if key in seen:
                        db.execute("INSERT INTO data_quality_issues(source,raw_url,raw_title,issue_type,details,detected_at) VALUES(?,?,?,?,?,?)", (str(source_name), record["url"], record["title"], "duplicate_input", "duplicate URL", started)); continue
                    seen.add(key)
                    try:
                        db.execute("INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)", (str(source_name), url, " ".join(record["title"].split()), record["first_seen_at"], record["last_seen_at"]))
                    except sqlite3.IntegrityError as exc:
                        db.execute("INSERT INTO data_quality_issues(source,raw_url,raw_title,issue_type,details,detected_at) VALUES(?,?,?,?,?,?)", (str(source_name), record["url"], record["title"], "duplicate_input", str(exc), started))
            for source_name, headlines in (payload.get("legacy_headlines", {}) or {}).items():
                if isinstance(headlines, list):
                    for headline in headlines:
                        if isinstance(headline, str): db.execute("INSERT OR IGNORE INTO legacy_headlines(source,headline) VALUES(?,?)", (source_name, headline))
            for source_name, keys in (payload.get("latest_snapshot", {}) or {}).items():
                if isinstance(keys, list):
                    for key in keys:
                        if isinstance(key, str): db.execute("INSERT OR IGNORE INTO latest_snapshots(source,snapshot_key) VALUES(?,?)", (source_name, key))
            for source_name, retry_at in (payload.get("rate_limits", {}) or {}).items():
                if isinstance(retry_at, str): db.execute("INSERT OR REPLACE INTO rate_limits(source,retry_at) VALUES(?,?)", (source_name, retry_at))
            db.execute("UPDATE migration_runs SET completed_at=?,status=? WHERE migration_id=?", (_now(), "success", run))
            if not integrity_ok(db): raise RuntimeError("SQLite integrity check failed")
        db.close()
        if target.exists(): target.unlink()
        os.replace(temp, target)
        return target
    finally:
        if "db" in locals():
            db.close()
        temp.unlink(missing_ok=True)

def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Migrate schema-v2 JSON to SQLite")
    parser.add_argument("json_path", type=Path); parser.add_argument("--database", type=Path)
    args = parser.parse_args(); migrate_json(args.json_path, args.database); return 0

if __name__ == "__main__":
    raise SystemExit(main())
