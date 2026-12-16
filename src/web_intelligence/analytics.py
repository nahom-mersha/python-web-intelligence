"""Small read-only SQL reports over the intelligence database."""
from __future__ import annotations

from .database import connect, initialize

def articles_by_source(path=None):
    with connect(path) as db:
        return [dict(row) for row in db.execute("SELECT source, COUNT(*) AS article_count FROM articles GROUP BY source ORDER BY article_count DESC, source")]

def articles_by_category(path=None):
    with connect(path) as db:
        return [dict(row) for row in db.execute("SELECT category, COUNT(*) AS article_count FROM article_classifications GROUP BY category ORDER BY article_count DESC, category")]

def top_relevant_articles(limit=10, path=None):
    if limit < 0: raise ValueError("limit must be non-negative")
    with connect(path) as db:
        return [dict(row) for row in db.execute("SELECT a.title, a.source, s.score, s.explanation, a.url FROM article_scores s JOIN articles a ON a.article_id=s.article_id ORDER BY s.score DESC, s.scored_at DESC LIMIT ?", (limit,))]

def summary_coverage(path=None):
    with connect(path) as db:
        rows = [dict(row) for row in db.execute("SELECT status, COUNT(*) AS count FROM article_summaries GROUP BY status")]
    counts = {row["status"]: row["count"] for row in rows}
    total = sum(counts.values()); success = counts.get("success", 0)
    return {"success": success, "failed": counts.get("failed", 0), "skipped": counts.get("skipped", 0), "total": total, "success_percentage": (success * 100.0 / total if total else 0.0)}

def daily_ingestion(path=None):
    with connect(path) as db:
        return [dict(row) for row in db.execute("SELECT substr(first_seen_at, 1, 10) AS ingestion_date, COUNT(*) AS article_count FROM articles GROUP BY ingestion_date ORDER BY ingestion_date")]

def reports(path=None, limit=10):
    return {"articles_by_source": articles_by_source(path), "articles_by_category": articles_by_category(path), "top_relevant_articles": top_relevant_articles(limit, path), "summary_coverage": summary_coverage(path), "daily_ingestion": daily_ingestion(path)}
