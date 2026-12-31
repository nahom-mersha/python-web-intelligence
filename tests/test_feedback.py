from datetime import datetime
import sqlite3

import pytest

from web_intelligence import cli
from web_intelligence.database import connect, feedback_article_details, initialize, pending_feedback, record_feedback


def add_article(db, title, *, classified=True, scored=True):
    db.execute(
        "INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)",
        ("source", f"https://example.test/{title}", title, "2026-01-01T00:00:00+00:00", "2026-01-02T00:00:00+00:00"),
    )
    article_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
    if classified:
        db.execute(
            "INSERT INTO article_classifications(article_id,category,classified_at) VALUES(?,?,?)",
            (article_id, "Robotics", "2026-01-02T00:00:00+00:00"),
        )
    if scored:
        db.execute(
            "INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)",
            (article_id, 42, "first", "2026-01-02T00:00:00+00:00"),
        )
        db.execute(
            "INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)",
            (article_id, 77, "latest", "2026-01-03T00:00:00+00:00"),
        )
    return article_id


def test_pending_feedback_requires_classification_and_score_and_returns_latest(tmp_path):
    path = tmp_path / "feedback.db"
    with connect(path) as db:
        initialize(db)
        expected_id = add_article(db, "ready")
        add_article(db, "unclassified", classified=False)
        add_article(db, "unscored", scored=False)

    rows = pending_feedback(path)
    assert len(rows) == 1
    assert dict(rows[0]) == {
        "article_id": expected_id,
        "title": "ready",
        "source": "source",
        "url": "https://example.test/ready",
        "category": "Robotics",
        "score": 77,
    }


def test_feedback_article_details_returns_only_requested_article_and_latest_records(tmp_path):
    path = tmp_path / "feedback-details.db"
    with connect(path) as db:
        initialize(db)
        article_id = add_article(db, "ready")
        unrelated_id = add_article(db, "unrelated")
        db.execute(
            "INSERT INTO article_summaries(article_id,summary,model,processed_at,status,error) VALUES(?,?,?,?,?,?)",
            (article_id, "Older summary", "old-model", "2026-01-02T00:00:00+00:00", "success", None),
        )
        db.execute(
            "INSERT INTO article_summaries(article_id,summary,model,processed_at,status,error) VALUES(?,?,?,?,?,?)",
            (article_id, "Latest summary", "new-model", "2026-01-04T00:00:00+00:00", "success", None),
        )

    details = feedback_article_details(article_id, path)
    assert details == {
        "article_id": article_id,
        "title": "ready",
        "source": "source",
        "url": "https://example.test/ready",
        "categories": ["Robotics"],
        "score": 77,
        "score_explanation": "latest",
        "summary": "Latest summary",
        "summary_status": "success",
        "summary_model": "new-model",
        "summary_error": None,
    }
    assert feedback_article_details(unrelated_id, path)["article_id"] == unrelated_id
    assert feedback_article_details(99999, path) is None


def test_feedback_article_details_handles_missing_summary(tmp_path):
    path = tmp_path / "feedback-details.db"
    with connect(path) as db:
        initialize(db)
        article_id = add_article(db, "without summary")

    details = feedback_article_details(article_id, path)
    assert details["summary"] is None
    assert details["summary_status"] is None
    assert details["summary_model"] is None
    assert details["summary_error"] is None


def test_feedback_timestamp_duplicate_rejection_and_cascade(tmp_path):
    path = tmp_path / "feedback.db"
    with connect(path) as db:
        initialize(db)
        article_id = add_article(db, "ready")
    record_feedback(article_id, "relevant", path)
    with connect(path) as db:
        row = db.execute("SELECT label,created_at FROM article_feedback WHERE article_id=?", (article_id,)).fetchone()
        assert row["label"] == "relevant"
        timestamp = datetime.fromisoformat(row["created_at"])
        assert timestamp.utcoffset().total_seconds() == 0
        with pytest.raises(sqlite3.IntegrityError):
            record_feedback(article_id, "irrelevant", path)
        assert db.execute("SELECT label FROM article_feedback WHERE article_id=?", (article_id,)).fetchone()[0] == "relevant"
        db.execute("DELETE FROM articles WHERE article_id=?", (article_id,))
        assert db.execute("SELECT count(*) FROM article_feedback").fetchone()[0] == 0


@pytest.mark.parametrize("label", ["relevant", "irrelevant", "skip"])
def test_feedback_stores_categorical_assessment_and_optional_score_independently(tmp_path, label):
    path = tmp_path / f"assessment-{label}.db"
    with connect(path) as db:
        initialize(db)
        article_id = add_article(db, label)

    score = 10 if label == "irrelevant" else 85 if label == "relevant" else None
    record_feedback(article_id, label, path, relevance_score=score)
    with connect(path) as db:
        saved = db.execute(
            "SELECT label,relevance_score,created_at FROM article_feedback WHERE article_id=?",
            (article_id,),
        ).fetchone()
    assert saved["label"] == label
    assert saved["relevance_score"] == score
    assert datetime.fromisoformat(saved["created_at"]).utcoffset().total_seconds() == 0


def test_feedback_accepts_skip_without_score_and_validates_numeric_score(tmp_path):
    path = tmp_path / "score-validation.db"
    with connect(path) as db:
        initialize(db)
        article_id = add_article(db, "optional score")
    record_feedback(article_id, "skip", path)
    with connect(path) as db:
        assert db.execute("SELECT relevance_score FROM article_feedback WHERE article_id=?", (article_id,)).fetchone()[0] is None
        second_article_id = add_article(db, "categorical only")
    record_feedback(second_article_id, "relevant", path)
    with connect(path) as db:
        assert db.execute("SELECT relevance_score FROM article_feedback WHERE article_id=?", (second_article_id,)).fetchone()[0] is None

    for score in (-1, 101, 42.5, True, "50"):
        with pytest.raises(ValueError, match="integer between 0 and 100"):
            record_feedback(999, "relevant", path, relevance_score=score)


def test_legacy_feedback_migration_preserves_existing_assessment_and_timestamp(tmp_path):
    path = tmp_path / "legacy-feedback.db"
    with connect(path) as db:
        db.execute("CREATE TABLE articles (article_id INTEGER PRIMARY KEY, source TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL, first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL)")
        db.execute("INSERT INTO articles VALUES(1,'source','https://example.test/legacy','Legacy','first','last')")
        db.execute("CREATE TABLE article_feedback (article_id INTEGER PRIMARY KEY REFERENCES articles(article_id) ON DELETE CASCADE, label TEXT NOT NULL CHECK(label IN ('relevant','irrelevant')), created_at TEXT NOT NULL)")
        db.execute("INSERT INTO article_feedback VALUES(1,'relevant','2026-12-30T12:00:00+00:00')")

    with connect(path) as db:
        initialize(db)
        saved = db.execute("SELECT label,created_at,relevance_score FROM article_feedback WHERE article_id=1").fetchone()
        assert tuple(saved) == ("relevant", "2026-12-30T12:00:00+00:00", None)
        schema = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='article_feedback'").fetchone()[0]
        assert "'skip'" in schema
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE article_feedback SET relevance_score=101 WHERE article_id=1")


def test_invalid_feedback_label_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="Feedback label"):
        record_feedback(1, "maybe", tmp_path / "feedback.db")


@pytest.mark.parametrize(("decision", "expected"), [("r", "relevant"), ("i", "irrelevant")])
def test_feedback_cli_records_selection_and_then_quits(monkeypatch, capsys, decision, expected):
    rows = [
        {"article_id": 9, "title": "Robotics update", "source": "source", "url": "https://example.test/a", "category": "Robotics", "score": 77}
    ]
    calls = []
    monkeypatch.setattr(cli, "pending_feedback", lambda: rows)
    monkeypatch.setattr(cli, "record_feedback", lambda article_id, label: calls.append((article_id, label)))
    inputs = iter(["1", decision, "q"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(inputs))

    assert cli.main(["--feedback"]) == 0
    assert calls == [(9, expected)]
    output = capsys.readouterr().out
    assert "Robotics update" in output
    assert f"Recorded {expected} feedback" in output


def test_feedback_cli_skip_and_invalid_inputs_do_not_record(monkeypatch, capsys):
    row = {"article_id": 9, "title": "Robotics update", "source": "source", "url": "https://example.test/a", "category": "Robotics", "score": 77}
    monkeypatch.setattr(cli, "pending_feedback", lambda: [row])
    monkeypatch.setattr(cli, "record_feedback", lambda *_args: pytest.fail("feedback must not be written"))
    inputs = iter(["0", "1", "x", "1", "s", "q"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(inputs))

    assert cli.main(["--feedback"]) == 0
    output = capsys.readouterr().out
    assert "listed article number" in output
    assert "Enter r, i, s, or q." in output
    assert "Skipped; no feedback was recorded." in output


@pytest.mark.parametrize("args", [
    ["--feedback", "--analytics"],
    ["--feedback", "--daily-report"],
    ["--feedback", "--reprocess-existing"],
    ["--feedback", "--summary-limit", "2"],
    ["--feedback", "--summary-limit", "5"],
])
def test_feedback_cli_rejects_incompatible_arguments(args):
    with pytest.raises(SystemExit) as exc:
        cli.main(args)
    assert exc.value.code == 2


def test_feedback_cli_empty_queue_does_not_run_pipeline(monkeypatch, capsys):
    monkeypatch.setattr(cli, "pending_feedback", lambda: [])
    monkeypatch.setattr(cli, "run", lambda *_args: pytest.fail("normal pipeline must not run"))
    assert cli.main(["--feedback"]) == 0
    assert "No unreviewed" in capsys.readouterr().out
