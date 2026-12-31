"""Small read-only SQL reports over the intelligence database."""
from __future__ import annotations

from .database import connect, initialize

def articles_by_source(path=None):
    with connect(path) as db:
        return [dict(row) for row in db.execute("SELECT source, COUNT(*) AS article_count FROM articles GROUP BY source ORDER BY article_count DESC, source")]

def articles_by_category(path=None):
    with connect(path) as db:
        return [dict(row) for row in db.execute("SELECT category, COUNT(*) AS article_count FROM article_classifications GROUP BY category ORDER BY article_count DESC, category")]

def article_categorization_coverage(path=None):
    """Count distinct articles with and without stored category associations."""
    with connect(path) as db:
        row = db.execute("""
            SELECT COUNT(DISTINCT c.article_id) AS categorized,
                   COUNT(DISTINCT a.article_id) - COUNT(DISTINCT c.article_id) AS uncategorized
            FROM articles AS a
            LEFT JOIN article_classifications AS c ON c.article_id = a.article_id
        """).fetchone()
    return {"categorized": row["categorized"], "uncategorized": row["uncategorized"]}

def top_relevant_articles(limit=10, path=None):
    if limit < 0: raise ValueError("limit must be non-negative")
    with connect(path) as db:
        return [dict(row) for row in db.execute("SELECT a.title, a.source, s.score, s.explanation, a.url FROM article_scores s JOIN articles a ON a.article_id=s.article_id ORDER BY s.score DESC, s.scored_at DESC LIMIT ?", (limit,))]

def summary_coverage(path=None):
    with connect(path) as db:
        rows = db.execute("""
            WITH categorized AS (
                SELECT DISTINCT article_id FROM article_classifications
            ), latest_summary AS (
                SELECT article_id, status,
                       ROW_NUMBER() OVER (
                           PARTITION BY article_id
                           ORDER BY processed_at DESC, summary_id DESC
                       ) AS row_number
                FROM article_summaries
            )
            SELECT COALESCE(s.status, 'not_tried') AS status, COUNT(*) AS count
            FROM categorized AS c
            LEFT JOIN latest_summary AS s
              ON s.article_id = c.article_id AND s.row_number = 1
            GROUP BY COALESCE(s.status, 'not_tried')
        """).fetchall()
        raw_rows = db.execute("SELECT status, COUNT(*) AS count FROM article_summaries GROUP BY status").fetchall()
    counts = {row["status"]: row["count"] for row in rows}
    raw_counts = {row["status"]: row["count"] for row in raw_rows}
    total = sum(raw_counts.values())
    success = raw_counts.get("success", 0)
    return {
        "success": counts.get("success", 0),
        "failed": counts.get("failed", 0),
        "skipped": counts.get("skipped", 0),
        "not_tried": counts.get("not_tried", 0),
        "categorized_total": sum(counts.values()),
        "total": total,
        "success_percentage": success * 100.0 / total if total else 0.0,
    }

def daily_ingestion(path=None):
    with connect(path) as db:
        return [dict(row) for row in db.execute("SELECT substr(first_seen_at, 1, 10) AS ingestion_date, COUNT(*) AS article_count FROM articles GROUP BY ingestion_date ORDER BY ingestion_date")]

def score_distribution(path=None):
    """Count articles by their latest stored score, including unscored articles."""
    score_ranges = ("0–19", "20–39", "40–59", "60–79", "80–100", "Not scored")
    with connect(path) as db:
        rows = db.execute("""
            WITH latest_article_scores AS (
                SELECT a.article_id,
                       (SELECT s.score
                        FROM article_scores AS s
                        WHERE s.article_id = a.article_id
                        ORDER BY s.scored_at DESC, s.score_id DESC
                        LIMIT 1) AS score
                FROM articles AS a
            )
            SELECT CASE
                       WHEN score IS NULL THEN 'Not scored'
                       WHEN score < 20 THEN '0–19'
                       WHEN score < 40 THEN '20–39'
                       WHEN score < 60 THEN '40–59'
                       WHEN score < 80 THEN '60–79'
                       ELSE '80–100'
                   END AS score_range,
                   COUNT(*) AS article_count
            FROM latest_article_scores
            GROUP BY score_range
        """).fetchall()
    counts = {row["score_range"]: row["article_count"] for row in rows}
    return [{"score_range": score_range, "article_count": counts[score_range]} for score_range in score_ranges if score_range in counts]

def _feedback_stats(total, relevant, irrelevant):
    decisions = relevant + irrelevant
    return {
        "total": total,
        "relevant": relevant,
        "irrelevant": irrelevant,
        "relevance_percentage": relevant * 100.0 / decisions if decisions else 0.0,
    }

def feedback_summary(path=None):
    with connect(path) as db:
        row = db.execute("""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN label = 'relevant' THEN 1 ELSE 0 END) AS relevant,
                   SUM(CASE WHEN label = 'irrelevant' THEN 1 ELSE 0 END) AS irrelevant
            FROM article_feedback
        """).fetchone()
    return _feedback_stats(row["total"], row["relevant"] or 0, row["irrelevant"] or 0)


def feedback_assessment_analytics(path=None):
    """Return categorical, numeric-score, and human/automated comparisons."""
    categorical_labels = (("relevant", "Relevant"), ("irrelevant", "Irrelevant"), ("skip", "Skip"))
    score_ranges = ("0–20", "21–40", "41–60", "61–80", "81–100")
    with connect(path) as db:
        initialize(db)
        label_counts = {
            row["label"]: row["count"]
            for row in db.execute("SELECT label, COUNT(*) AS count FROM article_feedback GROUP BY label")
        }
        score_counts = {
            row["bucket"]: row["count"]
            for row in db.execute("""
                SELECT CASE
                         WHEN relevance_score <= 20 THEN '0–20'
                         WHEN relevance_score <= 40 THEN '21–40'
                         WHEN relevance_score <= 60 THEN '41–60'
                         WHEN relevance_score <= 80 THEN '61–80'
                         ELSE '81–100'
                       END AS bucket,
                       COUNT(*) AS count
                FROM article_feedback
                WHERE relevance_score IS NOT NULL
                GROUP BY bucket
            """)
        }
        comparisons = db.execute("""
            SELECT f.relevance_score AS human_score,
                   (SELECT score FROM article_scores AS s
                    WHERE s.article_id = f.article_id
                    ORDER BY s.scored_at DESC, s.score_id DESC LIMIT 1) AS automated_score
            FROM article_feedback AS f
            WHERE f.relevance_score IS NOT NULL
              AND EXISTS (SELECT 1 FROM article_scores AS s WHERE s.article_id = f.article_id)
            ORDER BY f.article_id
        """).fetchall()
    return {
        "categorical_distribution": [
            {"assessment": display, "count": label_counts.get(label, 0)}
            for label, display in categorical_labels
        ],
        "score_distribution": [
            {"score_range": label, "count": score_counts.get(label, 0)}
            for label in score_ranges
        ],
        "human_vs_automated": [dict(row) for row in comparisons],
    }

def feedback_by_source(path=None):
    with connect(path) as db:
        rows = db.execute("""
            SELECT a.source,
                   COUNT(*) AS total,
                   SUM(CASE WHEN f.label = 'relevant' THEN 1 ELSE 0 END) AS relevant,
                   SUM(CASE WHEN f.label = 'irrelevant' THEN 1 ELSE 0 END) AS irrelevant
            FROM article_feedback AS f
            JOIN articles AS a ON a.article_id = f.article_id
            GROUP BY a.source
            ORDER BY total DESC, a.source
        """).fetchall()
    return [{"source": row["source"], **_feedback_stats(row["total"], row["relevant"], row["irrelevant"])} for row in rows]

def feedback_by_category(path=None):
    with connect(path) as db:
        rows = db.execute("""
            SELECT COALESCE(c.category, 'Unclassified') AS category,
                   COUNT(DISTINCT f.article_id) AS total,
                   COUNT(DISTINCT CASE WHEN f.label = 'relevant' THEN f.article_id END) AS relevant,
                   COUNT(DISTINCT CASE WHEN f.label = 'irrelevant' THEN f.article_id END) AS irrelevant
            FROM article_feedback AS f
            LEFT JOIN article_classifications AS c ON c.article_id = f.article_id
            GROUP BY COALESCE(c.category, 'Unclassified')
            ORDER BY total DESC, category
        """).fetchall()
    return [{"category": row["category"], **_feedback_stats(row["total"], row["relevant"], row["irrelevant"])} for row in rows]

def reports(path=None, limit=10):
    feedback_rows = [{"group_type": "overall", "group": "All feedback", **feedback_summary(path)}]
    feedback_rows.extend({"group_type": "source", "group": row["source"], **{key: value for key, value in row.items() if key != "source"}} for row in feedback_by_source(path))
    feedback_rows.extend({"group_type": "category", "group": row["category"], **{key: value for key, value in row.items() if key != "category"}} for row in feedback_by_category(path))
    return {"articles_by_source": articles_by_source(path), "articles_by_category": articles_by_category(path), "top_relevant_articles": top_relevant_articles(limit, path), "summary_coverage": [summary_coverage(path)], "daily_ingestion": daily_ingestion(path), "feedback": feedback_rows}
