"""CSV exports for SQLite intelligence data."""
from __future__ import annotations
import csv
from pathlib import Path
from .database import connect

EXPORTS = {
    "articles": ("articles.csv", "SELECT article_id,source,title,url,first_seen_at,last_seen_at FROM articles", ("article_id","source","title","url","first_seen_at","last_seen_at")),
    "classifications": ("classifications.csv", "SELECT c.article_id,a.title,c.category,c.matched_keywords FROM article_classifications c JOIN articles a ON a.article_id=c.article_id", ("article_id","title","category","matched_keywords")),
    "scores": ("scores.csv", "SELECT s.article_id,a.title,s.score,s.explanation,s.scored_at FROM article_scores s JOIN articles a ON a.article_id=s.article_id", ("article_id","title","score","explanation","scored_at")),
    "summaries": ("summaries.csv", "SELECT s.article_id,a.title,s.summary,s.model,s.status,s.processed_at FROM article_summaries s JOIN articles a ON a.article_id=s.article_id", ("article_id","title","summary","model","status","processed_at")),
}

def export_all(path=None, output_dir: str | Path = "exports") -> dict[str, tuple[Path, int]]:
    destination = Path(output_dir); destination.mkdir(parents=True, exist_ok=True)
    result = {}
    with connect(path) as db:
        for name, (filename, query, headers) in EXPORTS.items():
            target = destination / filename
            rows = db.execute(query)
            count = 0
            with target.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle); writer.writerow(headers)
                for row in rows:
                    writer.writerow([row[column] for column in headers]); count += 1
            result[name] = (target, count)
    return result
