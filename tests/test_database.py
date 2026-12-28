import sqlite3
from web_intelligence.database import connect, initialize

def test_schema_and_foreign_keys(tmp_path):
    db = connect(tmp_path / "x.db"); initialize(db)
    assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"articles", "article_classifications", "article_scores", "article_summaries", "article_feedback", "data_quality_issues", "legacy_headlines", "migration_runs", "latest_snapshots", "rate_limits"} <= tables
    db.execute("INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES('s','u','t','a','b')")
    aid = db.execute("SELECT article_id FROM articles").fetchone()[0]
    db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)", (aid, 100, 'x', 'now'))
    db.commit()
    try:
        db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)", (999, 1, 'x', 'now'))
    except sqlite3.IntegrityError:
        pass
    else: raise AssertionError('foreign key not enforced')
