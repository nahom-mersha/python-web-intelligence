import pytest

from web_intelligence.database import connect, explore_articles, feedback_article_details, initialize, retry_failed_summary
from web_intelligence.summarization import SummaryResult


def create_database(path):
    with connect(path) as db:
        initialize(db)


def add_article(db, title, source="source-a", url=None, last_seen="2026-01-01T00:00:00+00:00"):
    url = url or f"https://example.test/{title.replace(' ', '-')}"
    db.execute(
        "INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)",
        (source, url, title, last_seen, last_seen),
    )
    return db.execute("SELECT last_insert_rowid()").fetchone()[0]


def add_category(db, article_id, category):
    db.execute(
        "INSERT INTO article_classifications(article_id,category,classified_at) VALUES(?,?,?)",
        (article_id, category, "2026-01-02T00:00:00+00:00"),
    )


def add_score(db, article_id, score, scored_at, explanation="test explanation"):
    db.execute(
        "INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)",
        (article_id, score, explanation, scored_at),
    )


def add_summary(db, article_id, summary, processed_at, status="success", model="test-model", error=None):
    db.execute(
        "INSERT INTO article_summaries(article_id,summary,model,processed_at,status,error) VALUES(?,?,?,?,?,?)",
        (article_id, summary, model, processed_at, status, error),
    )


def test_empty_database_returns_no_articles(tmp_path):
    path = tmp_path / "empty.db"
    create_database(path)

    assert explore_articles(path=path) == []


def test_title_search_treats_percent_and_underscore_as_literal_text(tmp_path):
    path = tmp_path / "search.db"
    with connect(path) as db:
        initialize(db)
        matching_id = add_article(db, "Margin 50%_Growth outlook")
        add_article(db, "Margin 50XXGrowth outlook")

    rows = explore_articles(search_text="50%_growth", path=path)

    assert [row["article_id"] for row in rows] == [matching_id]


def test_source_and_category_filters_keep_all_categories_visible(tmp_path):
    path = tmp_path / "categories.db"
    with connect(path) as db:
        initialize(db)
        selected_id = add_article(db, "Robotics production news", source="source-a")
        other_id = add_article(db, "Robotics energy news", source="source-b")
        add_category(db, selected_id, "Robotics")
        add_category(db, selected_id, "Manufacturing")
        add_category(db, other_id, "Robotics")
        add_category(db, other_id, "Energy Technology")

    rows = explore_articles(source="source-a", category="Robotics", path=path)

    assert len(rows) == 1
    assert rows[0]["article_id"] == selected_id
    assert rows[0]["source"] == "source-a"
    assert rows[0]["categories"] == ["Manufacturing", "Robotics"]


def test_score_range_uses_latest_score_and_leaves_unscored_visible_without_filter(tmp_path):
    path = tmp_path / "scores.db"
    with connect(path) as db:
        initialize(db)
        low_latest_id = add_article(db, "Latest score is low")
        high_id = add_article(db, "High score", last_seen="2026-01-02T00:00:00+00:00")
        unscored_id = add_article(db, "No score", last_seen="2026-01-03T00:00:00+00:00")
        add_score(db, low_latest_id, 90, "2026-01-01T10:00:00+00:00", "old high score")
        add_score(db, low_latest_id, 20, "2026-01-02T10:00:00+00:00", "latest low score")
        add_score(db, high_id, 80, "2026-01-02T10:00:00+00:00", "latest high score")

    all_rows = explore_articles(path=path)
    filtered_rows = explore_articles(score_range=(20, 80), path=path)

    assert {row["article_id"] for row in all_rows} == {low_latest_id, high_id, unscored_id}
    assert {row["article_id"] for row in filtered_rows} == {low_latest_id, high_id}
    assert {row["score"] for row in filtered_rows} == {20, 80}
    assert all(row["article_id"] != unscored_id for row in filtered_rows)


def test_feedback_status_filters_all_pending_relevant_and_irrelevant(tmp_path):
    path = tmp_path / "feedback.db"
    with connect(path) as db:
        initialize(db)
        pending_id = add_article(db, "Pending article")
        relevant_id = add_article(db, "Relevant article")
        irrelevant_id = add_article(db, "Irrelevant article")
        skip_id = add_article(db, "Skipped assessment")
        db.execute("INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)", (relevant_id, "relevant", "2026-01-02"))
        db.execute("INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)", (irrelevant_id, "irrelevant", "2026-01-02"))
        db.execute("INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)", (skip_id, "skip", "2026-01-02"))

    all_rows = explore_articles(path=path)
    pending_rows = explore_articles(feedback_status="Pending", path=path)
    relevant_rows = explore_articles(feedback_status="Relevant", path=path)
    irrelevant_rows = explore_articles(feedback_status="Irrelevant", path=path)
    skip_rows = explore_articles(feedback_status="Skip", path=path)

    assert {row["article_id"] for row in all_rows} == {pending_id, relevant_id, irrelevant_id, skip_id}
    assert {row["article_id"] for row in pending_rows} == {pending_id}
    assert {row["article_id"] for row in relevant_rows} == {relevant_id}
    assert {row["article_id"] for row in irrelevant_rows} == {irrelevant_id}
    assert {row["article_id"] for row in skip_rows} == {skip_id}
    assert all(row["feedback_status"] == "Pending" for row in pending_rows)


def test_summary_status_filter_uses_latest_attempt_and_combines_with_filters(tmp_path):
    path = tmp_path / "summary-filter.db"
    with connect(path) as db:
        initialize(db)
        success_id = add_article(db, "Summary included", source="source-a")
        failed_id = add_article(db, "Failed summary", source="source-a")
        skipped_id = add_article(db, "Skipped summary", source="source-b")
        empty_id = add_article(db, "Empty summary", source="source-b")
        missing_id = add_article(db, "Missing summary", source="source-b")
        add_summary(db, success_id, "  useful summary  ", "2026-01-03", status="success")
        add_summary(db, failed_id, "failed text", "2026-01-03", status="failed")
        add_summary(db, skipped_id, "skipped text", "2026-01-03", status="skipped")
        add_summary(db, empty_id, "   ", "2026-01-03", status="success")
        add_summary(db, missing_id, None, "2026-01-03", status="success")
        add_category(db, success_id, "Robotics")
        add_score(db, success_id, 85, "2026-01-03")

    assert {row["article_id"] for row in explore_articles(path=path)} == {success_id, failed_id, skipped_id, empty_id, missing_id}
    assert {row["article_id"] for row in explore_articles(summary_status="All articles", path=path)} == {success_id, failed_id, skipped_id, empty_id, missing_id}
    assert {row["article_id"] for row in explore_articles(summary_status="Successful", path=path)} == {success_id, empty_id, missing_id}
    assert {row["article_id"] for row in explore_articles(summary_status="Failed — needs retry", path=path)} == {failed_id}
    assert {row["article_id"] for row in explore_articles(summary_status="Not tried", path=path)} == set()
    combined = explore_articles(summary_status="Successful", source="source-a", category="Robotics", score_range=(80, 90), feedback_status="Pending", search_text="included", path=path)
    assert {row["article_id"] for row in combined} == {success_id}
    assert explore_articles(summary_status="Failed — needs retry", search_text="no match", path=path) == []


def test_summary_status_filter_uses_latest_attempt_not_historical_attempts(tmp_path):
    path = tmp_path / "summary-history.db"
    with connect(path) as db:
        initialize(db)
        failed_then_success = add_article(db, "Failed then successful")
        success_then_failed = add_article(db, "Successful then failed")
        add_summary(db, failed_then_success, None, "2026-01-02", status="failed")
        add_summary(db, failed_then_success, "Recovered summary", "2026-01-03", status="success")
        add_summary(db, success_then_failed, "Earlier summary", "2026-01-02", status="success")
        add_summary(db, success_then_failed, None, "2026-01-03", status="failed")

    assert [row["article_id"] for row in explore_articles(summary_status="Successful", path=path)] == [failed_then_success]
    assert [row["article_id"] for row in explore_articles(summary_status="Failed — needs retry", path=path)] == [success_then_failed]
    assert explore_articles(summary_status="Not tried", path=path) == []


def test_summary_status_not_tried_includes_only_articles_without_attempts(tmp_path):
    path = tmp_path / "not-tried.db"
    with connect(path) as db:
        initialize(db)
        tried_id = add_article(db, "Tried")
        untried_id = add_article(db, "Not tried")
        add_summary(db, tried_id, None, "2026-01-03", status="skipped")

    assert [row["article_id"] for row in explore_articles(summary_status="Not tried", path=path)] == [untried_id]


def test_latest_score_and_summary_ties_use_larger_record_id_and_return_one_article(tmp_path):
    path = tmp_path / "history.db"
    with connect(path) as db:
        initialize(db)
        article_id = add_article(db, "Article with history")
        add_category(db, article_id, "AI")
        add_category(db, article_id, "Robotics")
        tied_at = "2026-01-03T12:00:00+00:00"
        add_score(db, article_id, 25, tied_at, "earlier score id")
        add_score(db, article_id, 85, tied_at, "later score id")
        add_summary(db, article_id, "Earlier summary", tied_at, status="success")
        add_summary(db, article_id, None, tied_at, status="failed", model="latest-model", error="latest failure")

    rows = explore_articles(score_range=(80, 90), path=path)

    assert len(rows) == 1
    assert rows[0]["article_id"] == article_id
    assert rows[0]["score"] == 85
    assert rows[0]["score_explanation"] == "later score id"
    assert rows[0]["categories"] == ["AI", "Robotics"]
    assert rows[0]["summary"] is None
    assert rows[0]["summary_status"] == "failed"
    assert rows[0]["summary_model"] == "latest-model"
    assert rows[0]["summary_error"] == "latest failure"


def test_articles_without_related_records_remain_visible(tmp_path):
    path = tmp_path / "missing-details.db"
    with connect(path) as db:
        initialize(db)
        article_id = add_article(db, "Article without details")

    rows = explore_articles(path=path)

    assert len(rows) == 1
    assert rows[0] == {
        "article_id": article_id,
        "title": "Article without details",
        "source": "source-a",
        "url": "https://example.test/Article-without-details",
        "categories": [],
        "score": None,
        "score_explanation": None,
        "feedback_status": "Pending",
        "human_relevance_score": None,
        "summary": None,
        "summary_status": None,
        "summary_model": None,
        "summary_error": None,
    }


def test_retry_failed_summary_appends_history_and_refreshes_latest_status(tmp_path):
    path = tmp_path / "retry-summary.db"
    with connect(path) as db:
        initialize(db)
        article_id = add_article(db, "Retry me")
        add_category(db, article_id, "Robotics")
        add_score(db, article_id, 77, "2026-01-03")
        add_summary(db, article_id, None, "2026-01-02", status="failed", error="original failure")

    result = SummaryResult("https://example.test/Retry-me", "Fresh summary", "test-model", True)
    from unittest.mock import patch
    with patch("web_intelligence.database.summarize_article", return_value=result) as summarize:
        retry = retry_failed_summary(article_id, path)
    summarize.assert_called_once()
    assert retry.success
    details = feedback_article_details(article_id, path)
    assert details["summary_status"] == "success"
    assert details["summary"] == "Fresh summary"
    with connect(path) as db:
        attempts = db.execute("SELECT status,error FROM article_summaries WHERE article_id=? ORDER BY summary_id", (article_id,)).fetchall()
        assert [(row["status"], row["error"]) for row in attempts] == [("failed", "original failure"), ("success", None)]
        assert db.execute("SELECT COUNT(*) FROM article_scores WHERE article_id=?", (article_id,)).fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM article_classifications WHERE article_id=?", (article_id,)).fetchone()[0] == 1


@pytest.mark.parametrize("latest_status", ["success", "skipped"])
def test_retry_rejects_non_failed_latest_summary(tmp_path, latest_status):
    path = tmp_path / f"retry-{latest_status}.db"
    with connect(path) as db:
        initialize(db)
        article_id = add_article(db, "Not retryable")
        add_summary(db, article_id, "text" if latest_status == "success" else None, "2026-01-01", status=latest_status)
    with pytest.raises(ValueError, match="latest failed"):
        retry_failed_summary(article_id, path)


def test_retry_database_failure_does_not_report_persisted_success(tmp_path):
    path = tmp_path / "retry-persist-failure.db"
    with connect(path) as db:
        initialize(db)
        article_id = add_article(db, "Persistence failure")
        add_summary(db, article_id, None, "2026-01-01", status="failed")
    from unittest.mock import patch
    result = SummaryResult("https://example.test/Persistence-failure", "summary", "test-model", True)
    with patch("web_intelligence.database.summarize_article", return_value=result), patch("web_intelligence.database.connect", side_effect=[connect(path), OSError("database unavailable")]):
        with pytest.raises(OSError, match="database unavailable"):
            retry_failed_summary(article_id, path)


@pytest.mark.parametrize("feedback_status", ["unknown", "pending", "relevant", "irrelevant", ""])
def test_unsupported_feedback_status_is_rejected(tmp_path, feedback_status):
    with pytest.raises(ValueError, match="feedback_status"):
        explore_articles(feedback_status=feedback_status, path=tmp_path / "unused.db")


@pytest.mark.parametrize("score_range", [(101, 101), (-1, 10), (20, 10), (1,), (1, 2, 3), (True, 10), (1.5, 10)])
def test_invalid_score_range_is_rejected(tmp_path, score_range):
    with pytest.raises(ValueError, match="score_range"):
        explore_articles(score_range=score_range, path=tmp_path / "unused.db")
