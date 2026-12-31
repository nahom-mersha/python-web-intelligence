import ast
from pathlib import Path

import pytest
from web_intelligence.classification import CATEGORY_NAMES
from web_intelligence.database import connect, initialize

try:
    from streamlit.testing.v1 import AppTest
except ModuleNotFoundError:
    AppTest = None


SECTIONS = [
    "Overview & Analytics",
    "Article Explorer",
    "Human Feedback",
]
DESCRIPTIONS = [
    "A clear view of the signals and trends across your intelligence workspace.",
    "Search, filter, and inspect the articles collected by your intelligence pipeline.",
    "Add human context to article relevance and see feedback progress.",
]


def seed_overview_database(database_path):
    with connect(database_path) as db:
        initialize(db)
        records = [
            ("source-a", "article-1", "Robotics update", "2026-12-27T10:00:00+00:00", "Robotics"),
            ("source-b", "article-2", "AI update", "2026-12-28T10:00:00+00:00", "Artificial Intelligence"),
            ("source-a", "article-3", "General update", "2026-12-28T12:00:00+00:00", None),
        ]
        article_ids = {}
        for source, url, title, first_seen, category in records:
            db.execute(
                "INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)",
                (source, f"https://example.test/{url}", title, first_seen, first_seen),
            )
            article_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
            article_ids[url] = article_id
            if category:
                db.execute(
                    "INSERT INTO article_classifications(article_id,category,classified_at) VALUES(?,?,?)",
                    (article_id, category, first_seen),
                )

        db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)", (article_ids["article-1"], 10, "older", "2026-12-27T11:00:00+00:00"))
        db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)", (article_ids["article-1"], 75, "latest", "2026-12-27T12:00:00+00:00"))
        db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)", (article_ids["article-2"], 45, "latest", "2026-12-28T11:00:00+00:00"))
        db.execute("INSERT INTO article_summaries(article_id,model,processed_at,status) VALUES(?,?,?,?)", (article_ids["article-1"], "test", "2026-12-27T13:00:00+00:00", "success"))
        db.execute("INSERT INTO article_summaries(article_id,model,processed_at,status) VALUES(?,?,?,?)", (article_ids["article-2"], "test", "2026-12-28T13:00:00+00:00", "failed"))
        db.execute("INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)", (article_ids["article-1"], "relevant", "2026-12-27T14:00:00+00:00"))
        db.execute("INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)", (article_ids["article-3"], "irrelevant", "2026-12-28T14:00:00+00:00"))


def seed_explorer_database(database_path):
    with connect(database_path) as db:
        initialize(db)
        records = [
            ("source-a", "robotics", "Robotics 50%_breakthrough", "https://example.test/robotics", "2026-12-27T10:00:00+00:00"),
            ("source-b", "ai", "AI industry update", "https://example.test/ai", "2026-12-28T10:00:00+00:00"),
            ("source-a", "unclassified", "Unclassified news", "https://example.test/unclassified", "2026-12-28T12:00:00+00:00"),
            ("source-c", "bare", "Article without details", "https://example.test/bare", "2026-12-29T10:00:00+00:00"),
        ]
        article_ids = {}
        for source, key, title, url, seen_at in records:
            db.execute(
                "INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)",
                (source, url, title, seen_at, seen_at),
            )
            article_ids[key] = db.execute("SELECT last_insert_rowid()").fetchone()[0]

        for category in ("Artificial Intelligence", "Robotics"):
            db.execute(
                "INSERT INTO article_classifications(article_id,category,classified_at) VALUES(?,?,?)",
                (article_ids["robotics"], category, "2026-12-27T11:00:00+00:00"),
            )
        db.execute(
            "INSERT INTO article_classifications(article_id,category,classified_at) VALUES(?,?,?)",
            (article_ids["ai"], "Artificial Intelligence", "2026-12-28T11:00:00+00:00"),
        )

        db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)", (article_ids["robotics"], 20, "older score", "2026-12-27T11:00:00+00:00"))
        db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)", (article_ids["robotics"], 75, "Latest robotics score", "2026-12-27T12:00:00+00:00"))
        db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)", (article_ids["ai"], 45, "AI score", "2026-12-28T11:00:00+00:00"))

        db.execute("INSERT INTO article_summaries(article_id,summary,model,processed_at,status,error) VALUES(?,?,?,?,?,?)", (article_ids["robotics"], "Older robotics summary", "old-model", "2026-12-27T12:00:00+00:00", "success", None))
        db.execute("INSERT INTO article_summaries(article_id,summary,model,processed_at,status,error) VALUES(?,?,?,?,?,?)", (article_ids["robotics"], "Latest robotics summary", "latest-model", "2026-12-27T13:00:00+00:00", "success", None))
        db.execute("INSERT INTO article_summaries(article_id,summary,model,processed_at,status,error) VALUES(?,?,?,?,?,?)", (article_ids["ai"], None, "failure-model", "2026-12-28T12:00:00+00:00", "failed", "Summary unavailable"))

        db.execute("INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)", (article_ids["robotics"], "relevant", "2026-12-27T14:00:00+00:00"))
        db.execute("INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)", (article_ids["unclassified"], "irrelevant", "2026-12-28T14:00:00+00:00"))
    return article_ids


def seed_feedback_database(database_path, include_eligible=True):
    with connect(database_path) as db:
        initialize(db)
        article_ids = {}
        records = [
            ("source-a", "eligible-one", "Review this robotics story", "https://example.test/review-one"),
            ("source-b", "eligible-two", "Review this energy story", "https://example.test/review-two"),
            ("source-c", "unclassified", "No classification", "https://example.test/unclassified"),
            ("source-d", "unscored", "No score", "https://example.test/unscored"),
        ]
        for source, key, title, url in records:
            db.execute(
                "INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)",
                (source, url, title, "2026-12-29T10:00:00+00:00", "2026-12-29T10:00:00+00:00"),
            )
            article_ids[key] = db.execute("SELECT last_insert_rowid()").fetchone()[0]

        if include_eligible:
            for key, category, score in (
                ("eligible-one", "robotics", 80),
                ("eligible-two", "energy_technology", 65),
                ("unscored", "robotics", None),
            ):
                article_id = article_ids[key]
                db.execute(
                    "INSERT INTO article_classifications(article_id,category,classified_at) VALUES(?,?,?)",
                    (article_id, category, "2026-12-29T11:00:00+00:00"),
                )
                if score is not None:
                    db.execute(
                        "INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)",
                        (article_id, score, "Synthetic test score", "2026-12-29T12:00:00+00:00"),
                    )
            db.execute(
                "INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)",
                (article_ids["unclassified"], 50, "Unclassified test score", "2026-12-29T12:00:00+00:00"),
            )
            db.execute(
                "INSERT INTO article_summaries(article_id,summary,model,processed_at,status) VALUES(?,?,?,?,?)",
                (article_ids["eligible-one"], "Stored feedback review summary", "test-model", "2026-12-29T13:00:00+00:00", "success"),
            )
    return article_ids


def test_dashboard_declares_three_sections_and_loads_config_first():
    app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    tree = ast.parse(app_path.read_text(encoding="utf-8"))
    section_assignment = next(
        node for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "SECTIONS" for target in node.targets)
    )
    sections = ast.literal_eval(section_assignment.value)
    config_import = next(node for node in tree.body if isinstance(node, ast.Import) and any(alias.name == "web_intelligence.config" for alias in node.names))
    streamlit_import = next(node for node in tree.body if isinstance(node, ast.Import) and any(alias.name == "streamlit" for alias in node.names))

    assert list(sections) == SECTIONS
    assert config_import.lineno < streamlit_import.lineno


def test_human_feedback_uses_targeted_article_retrieval():
    app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    tree = ast.parse(app_path.read_text(encoding="utf-8"))
    render = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "render_human_feedback")
    calls = {node.func.id for node in ast.walk(render) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}

    assert "feedback_article_details" in calls
    assert "explore_articles" not in calls


def test_dashboard_navigation_smoke(tmp_path, monkeypatch):
    if AppTest is None:
        pytest.skip("Install the dashboard extra to run Streamlit AppTest")
    database_path = tmp_path / "dashboard-test.db"
    monkeypatch.setenv("WEB_INTELLIGENCE_DB_PATH", str(database_path))
    app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"

    app = AppTest.from_file(str(app_path)).run(timeout=30)

    assert not app.exception
    assert app.title[0].value == "Python News Intelligence"
    assert [tab.label for tab in app.tabs] == SECTIONS
    assert len(app.sidebar.radio) == 0

    for tab, section, description in zip(app.tabs, SECTIONS, DESCRIPTIONS):
        assert tab.header[0].value == section
        assert tab.caption[0].value == description

    assert database_path.exists()


@pytest.mark.parametrize("populated", [False, True])
def test_overview_renders_with_empty_and_populated_temporary_databases(tmp_path, monkeypatch, populated):
    if AppTest is None:
        pytest.skip("Install the dashboard extra to run Streamlit AppTest")
    database_path = tmp_path / "overview-test.db"
    if populated:
        seed_overview_database(database_path)
    monkeypatch.setenv("WEB_INTELLIGENCE_DB_PATH", str(database_path))
    app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"

    app = AppTest.from_file(str(app_path)).run(timeout=30)

    assert not app.exception
    overview = app.tabs[0]
    metric_values = {metric.label: metric.value for metric in overview.metric}
    overview_sections = {heading.value for heading in overview.subheader}
    assert {
        "Collection activity",
        "Articles by source",
        "Articles by category",
        "Relevance-score distribution",
        "Summary coverage",
    } <= overview_sections
    assert "Human feedback" not in overview_sections
    assert len(overview.dataframe) == 1
    assert len(overview.expander) == 0
    assert not {"Feedback relevance", "Submitted", "Relevant", "Irrelevant", "Relevance"}.intersection(metric_values)
    assert "Pending feedback" in metric_values
    assert "Categorized Articles" in metric_values
    assert "Uncategorized Articles" in metric_values
    if populated:
        assert metric_values["Total articles"] == "3"
        assert metric_values["Successful summaries"] == "1"
        assert metric_values["Pending feedback"] == "1"
        assert metric_values["Categorized Articles"] == "2"
        assert metric_values["Uncategorized Articles"] == "1"
        assert sum(int(metric_values[label]) for label in ("Categorized Articles", "Uncategorized Articles")) == int(metric_values["Total articles"])
        assert metric_values["Successful summary rate"] == "50.0%"
        assert len(app.echarts_chart) == 4
        assert "Successful summary rate" in metric_values
        assert "Not tried" in str(overview.dataframe[0].value)
        charts = {chart.alt: chart.spec for chart in app.echarts_chart}
        assert charts["Articles collected per day"]["xAxis"]["data"] == ["2026-12-27", "2026-12-28"]
        assert charts["Articles collected per day"]["series"][0]["data"] == [1, 2]
        assert charts["Articles by source"]["yAxis"]["data"] == ["source-a", "source-b"]
        assert charts["Articles by source"]["series"][0]["data"] == [2, 1]
        assert charts["Articles by category"]["yAxis"]["data"] == ["Artificial Intelligence", "Robotics"]
        assert charts["Articles by category"]["series"][0]["data"] == [1, 1]
        assert charts["Article counts by latest relevance-score range"]["yAxis"]["data"] == ["40–59", "60–79", "Not scored"]
        assert charts["Article counts by latest relevance-score range"]["series"][0]["data"] == [1, 1, 1]
        for chart in app.echarts_chart:
            assert chart.spec["tooltip"]["confine"] is True
            assert chart.theme == "streamlit"
        assert charts["Articles by source"]["series"][0]["itemStyle"]["color"] == "#4B8DFF"
    else:
        assert metric_values["Total articles"] == "0"
        assert metric_values["Successful summaries"] == "0"
        assert "Not tried" in str(overview.dataframe[0].value)
        assert metric_values["Pending feedback"] == "0"
        assert metric_values["Categorized Articles"] == "0"
        assert metric_values["Uncategorized Articles"] == "0"
        assert any("No article collection activity" in element.value for element in app.info)
        assert any("No articles are available for score distribution" in element.value for element in app.info)
        assert len(app.echarts_chart) == 0


def explorer_app(tmp_path, monkeypatch, populated=True):
    database_path = tmp_path / "explorer-test.db"
    article_ids = seed_explorer_database(database_path) if populated else None
    monkeypatch.setenv("WEB_INTELLIGENCE_DB_PATH", str(database_path))
    app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    return AppTest.from_file(str(app_path)).run(timeout=30), article_ids


def feedback_app(tmp_path, monkeypatch, include_eligible=True, database_name="feedback-dashboard-test.db"):
    database_path = tmp_path / database_name
    article_ids = seed_feedback_database(database_path, include_eligible=include_eligible)
    monkeypatch.setenv("WEB_INTELLIGENCE_DB_PATH", str(database_path))
    app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    return AppTest.from_file(str(app_path)).run(timeout=30), article_ids, database_path


def explorer_titles(app):
    return {element.value for element in app.tabs[1].subheader}


def test_article_explorer_empty_database_and_no_results_are_friendly(tmp_path, monkeypatch):
    app, _ = explorer_app(tmp_path, monkeypatch, populated=False)
    assert not app.exception
    assert any("No articles match" in item.value for item in app.tabs[1].info)
    assert "0 matching articles" in {item.value for item in app.tabs[1].caption}

    app.text_input(key="article-search").set_value("not present").run(timeout=30)
    assert not app.exception
    assert any("No articles match" in item.value for item in app.tabs[1].info)


@pytest.mark.parametrize("article_count,total_pages", [(0, 1), (1, 1), (20, 1), (21, 2), (454, 23)])
def test_article_explorer_paginates_all_result_sizes(tmp_path, monkeypatch, article_count, total_pages):
    database_path = tmp_path / f"pagination-{article_count}.db"
    with connect(database_path) as db:
        initialize(db)
        for index in range(article_count):
            db.execute(
                "INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)",
                ("source-a", f"https://example.test/{index}", f"Article {index:03}", "2026-12-29", f"2026-12-29T{index:04d}"),
            )
    monkeypatch.setenv("WEB_INTELLIGENCE_DB_PATH", str(database_path))
    app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    app = AppTest.from_file(str(app_path)).run(timeout=30)

    assert not app.exception
    assert f"{article_count} matching article{'s' if article_count != 1 else ''}" in {item.value for item in app.tabs[1].caption}
    titles = explorer_titles(app)
    assert len(titles) == min(article_count, 20)
    if article_count:
        assert f"Page 1 of {total_pages}" in {item.value for item in app.tabs[1].caption}
        assert app.button(key="article-explorer-previous").disabled
        if total_pages > 1:
            seen = set(titles)
            for page in range(2, total_pages + 1):
                app.button(key="article-explorer-next").click().run(timeout=30)
                assert f"Page {page} of {total_pages}" in {item.value for item in app.tabs[1].caption}
                seen.update(explorer_titles(app))
            assert len(seen) == article_count
            assert app.button(key="article-explorer-next").disabled


def test_article_explorer_filter_changes_reset_page_and_filters_paginate(tmp_path, monkeypatch):
    database_path = tmp_path / "pagination-filters.db"
    with connect(database_path) as db:
        initialize(db)
        for index in range(25):
            source = "source-a" if index < 21 else "source-b"
            title = f"Matching article {index:02}"
            db.execute(
                "INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)",
                (source, f"https://example.test/{index}", title, "2026-12-29", f"2026-12-29T{index:04d}"),
            )
            article_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
            db.execute("INSERT INTO article_classifications(article_id,category,classified_at) VALUES(?,?,?)", (article_id, "Robotics", "2026-12-29"))
            db.execute("INSERT INTO article_scores(article_id,score,explanation,scored_at) VALUES(?,?,?,?)", (article_id, 80 if index % 2 == 0 else 40, "test", "2026-12-29"))
            if index == 0:
                db.execute("INSERT INTO article_feedback(article_id,label,created_at) VALUES(?,?,?)", (article_id, "relevant", "2026-12-29"))
    monkeypatch.setenv("WEB_INTELLIGENCE_DB_PATH", str(database_path))
    app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    app = AppTest.from_file(str(app_path)).run(timeout=30)

    app.button(key="article-explorer-next").click().run(timeout=30)
    assert "Page 2 of 2" in {item.value for item in app.tabs[1].caption}
    app.selectbox(key="article-source-filter").set_value("source-b").run(timeout=30)
    assert "Page 1 of 1" in {item.value for item in app.tabs[1].caption}
    assert len(explorer_titles(app)) == 4
    assert {"Source: source-b · Categories: Robotics"} <= {item.value for item in app.tabs[1].caption}

    app.selectbox(key="article-source-filter").set_value("All")
    app.selectbox(key="article-category-filter").set_value("Robotics").run(timeout=30)
    assert "Page 1 of 2" in {item.value for item in app.tabs[1].caption}
    app.button(key="article-explorer-next").click().run(timeout=30)
    app.slider(key="article-score-filter").set_value((70, 90)).run(timeout=30)
    assert "Page 1 of 1" in {item.value for item in app.tabs[1].caption}
    assert len(explorer_titles(app)) == 13

    app.slider(key="article-score-filter").set_value((0, 100))
    app.selectbox(key="article-feedback-filter").set_value("Relevant").run(timeout=30)
    assert "Page 1 of 1" in {item.value for item in app.tabs[1].caption}
    assert len(explorer_titles(app)) == 1
    app.selectbox(key="article-feedback-filter").set_value("All")
    app.text_input(key="article-search").set_value("Matching article 2").run(timeout=30)
    assert "Page 1 of 1" in {item.value for item in app.tabs[1].caption}
    assert len(explorer_titles(app)) == 5


def test_article_explorer_summary_filter_paginates_counts_and_resets_page(tmp_path, monkeypatch):
    database_path = tmp_path / "summary-pagination.db"
    with connect(database_path) as db:
        initialize(db)
        for index in range(25):
            db.execute("INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES(?,?,?,?,?)", ("source-a", f"https://example.test/summary/{index}", f"Summary article {index:02}", "2026-12-29", f"2026-12-29T{index:04d}"))
            article_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
            if index < 21:
                db.execute("INSERT INTO article_summaries(article_id,summary,model,processed_at,status) VALUES(?,?,?,?,?)", (article_id, f"Summary content {index}", "test", "2026-12-29", "success"))
            elif index < 23:
                db.execute("INSERT INTO article_summaries(article_id,summary,model,processed_at,status) VALUES(?,?,?,?,?)", (article_id, None, "test", "2026-12-29", "failed"))
            elif index == 23:
                db.execute("INSERT INTO article_summaries(article_id,summary,model,processed_at,status) VALUES(?,?,?,?,?)", (article_id, None, "test", "2026-12-29", "skipped"))
    monkeypatch.setenv("WEB_INTELLIGENCE_DB_PATH", str(database_path))
    app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    app = AppTest.from_file(str(app_path)).run(timeout=30)

    assert "25 matching articles" in {item.value for item in app.tabs[1].caption}
    app.button(key="article-explorer-next").click().run(timeout=30)
    assert "Page 2 of 2" in {item.value for item in app.tabs[1].caption}
    assert app.selectbox(key="article-summary-filter").value == "All articles"
    app.selectbox(key="article-summary-filter").set_value("Successful").run(timeout=30)
    assert "21 matching articles" in {item.value for item in app.tabs[1].caption}
    assert "Page 1 of 2" in {item.value for item in app.tabs[1].caption}
    seen = set(explorer_titles(app))
    app.button(key="article-explorer-next").click().run(timeout=30)
    seen.update(explorer_titles(app))
    assert len(seen) == 21
    app.selectbox(key="article-summary-filter").set_value("Failed — needs retry").run(timeout=30)
    assert "2 matching articles" in {item.value for item in app.tabs[1].caption}
    assert "Page 1 of 1" in {item.value for item in app.tabs[1].caption}
    assert len(explorer_titles(app)) == 2
    assert sum(button.label == "Retry AI summary" for button in app.tabs[1].button) == 2
    app.selectbox(key="article-summary-filter").set_value("Not tried").run(timeout=30)
    assert "1 matching article" in {item.value for item in app.tabs[1].caption}
    app.selectbox(key="article-summary-filter").set_value("All articles").run(timeout=30)
    assert "25 matching articles" in {item.value for item in app.tabs[1].caption}
    empty_app, _ = explorer_app(tmp_path, monkeypatch, populated=False)
    empty_app.selectbox(key="article-summary-filter").set_value("Successful").run(timeout=30)
    assert "0 matching articles" in {item.value for item in empty_app.tabs[1].caption}


def test_article_explorer_displays_details_latest_records_and_missing_values(tmp_path, monkeypatch):
    app, _ = explorer_app(tmp_path, monkeypatch)
    assert not app.exception
    titles = explorer_titles(app)
    assert {"Robotics 50%_breakthrough", "AI industry update", "Unclassified news", "Article without details"} <= titles

    assert all(item.label == "Article details" for item in app.tabs[1].expander)
    robotics_details = next(
        item
        for item in app.tabs[1].expander
        if "Latest robotics summary" in {element.value for element in item.markdown}
    )
    assert "Latest robotics summary" in {item.value for item in robotics_details.markdown}
    assert "Latest robotics score" in {item.value for item in robotics_details.markdown}
    assert "Older robotics summary" not in {item.value for item in robotics_details.markdown}
    assert any(button.label == "Open original article" and button.url == "https://example.test/robotics" for button in app.tabs[1].link_button)
    detail_captions = {item.value for item in app.tabs[1].caption}
    assert "Summary status: Success" in detail_captions
    assert "Summary status: Failed" in detail_captions
    assert "Model: latest-model" in detail_captions
    assert "Model: failure-model" in detail_captions
    assert any("No stored summary text" in value for value in detail_captions)
    assert any("Summary detail: Summary unavailable" in item.value for item in app.tabs[1].warning)

    card_text = {item.value for item in app.tabs[1].caption}
    assert any("Artificial Intelligence, Robotics" in value for value in card_text)
    assert any("Unclassified" in value for value in card_text)
    assert any("Not scored" in item.value for item in app.tabs[1].markdown)
    status_text = {item.value for item in app.tabs[1].caption}
    assert {"Feedback status: Pending", "Feedback status: Relevant", "Feedback status: Irrelevant"} <= status_text


def test_article_explorer_search_source_category_and_score_filters(tmp_path, monkeypatch):
    app, _ = explorer_app(tmp_path, monkeypatch)
    assert len(explorer_titles(app) & {"Robotics 50%_breakthrough", "AI industry update", "Unclassified news", "Article without details"}) == 4

    app.text_input(key="article-search").set_value("50%_BREAKTHROUGH").run(timeout=30)
    assert explorer_titles(app) & {"Robotics 50%_breakthrough", "AI industry update", "Unclassified news", "Article without details"} == {"Robotics 50%_breakthrough"}
    app.text_input(key="article-search").set_value("")
    app.selectbox(key="article-source-filter").set_value("source-b").run(timeout=30)
    assert explorer_titles(app) & {"Robotics 50%_breakthrough", "AI industry update", "Unclassified news", "Article without details"} == {"AI industry update"}

    app.selectbox(key="article-source-filter").set_value("All")
    app.selectbox(key="article-category-filter").set_value("Artificial Intelligence").run(timeout=30)
    assert explorer_titles(app) & {"Robotics 50%_breakthrough", "AI industry update", "Unclassified news", "Article without details"} == {"Robotics 50%_breakthrough", "AI industry update"}

    app.selectbox(key="article-category-filter").set_value("All")
    app.slider(key="article-score-filter").set_value((70, 80)).run(timeout=30)
    assert explorer_titles(app) & {"Robotics 50%_breakthrough", "AI industry update", "Unclassified news", "Article without details"} == {"Robotics 50%_breakthrough"}


def test_article_explorer_lists_configured_categories_without_articles(tmp_path, monkeypatch):
    app, _ = explorer_app(tmp_path, monkeypatch)
    category_filter = app.selectbox(key="article-category-filter")
    assert set(CATEGORY_NAMES.values()) <= set(category_filter.options)

    category_with_no_articles = next(
        category
        for category in CATEGORY_NAMES.values()
        if category not in {"Artificial Intelligence", "Robotics"}
    )
    category_filter.set_value(category_with_no_articles).run(timeout=30)
    assert category_filter.options[0] == "All"
    assert not app.exception
    assert any("No articles match" in item.value for item in app.tabs[1].info)


def test_article_explorer_each_category_updates_titles_and_count(tmp_path, monkeypatch):
    app, _ = explorer_app(tmp_path, monkeypatch)
    options = app.selectbox(key="article-category-filter").options
    assert options[0] == "All"
    assert len(options) == len(set(options))
    assert set(options) == {"All"} | set(CATEGORY_NAMES.values())

    expected_by_category = {
        "All": {"Robotics 50%_breakthrough", "AI industry update", "Unclassified news", "Article without details"},
        "Artificial Intelligence": {"Robotics 50%_breakthrough", "AI industry update"},
        "Robotics": {"Robotics 50%_breakthrough"},
    }
    for category in options:
        app.selectbox(key="article-category-filter").set_value(category).run(timeout=30)
        assert not app.exception
        expected_titles = expected_by_category.get(category, set())
        assert explorer_titles(app) == expected_titles
        count = len(expected_titles)
        caption = f"{count} matching article{'s' if count != 1 else ''}"
        assert caption in {item.value for item in app.tabs[1].caption}


def test_article_explorer_feedback_status_filter(tmp_path, monkeypatch):
    app, _ = explorer_app(tmp_path, monkeypatch)
    article_titles = {"Robotics 50%_breakthrough", "AI industry update", "Unclassified news", "Article without details"}

    for status, expected in (
        ("Pending", {"AI industry update", "Article without details"}),
        ("Relevant", {"Robotics 50%_breakthrough"}),
        ("Irrelevant", {"Unclassified news"}),
    ):
        app.selectbox(key="article-feedback-filter").set_value(status).run(timeout=30)
        assert explorer_titles(app) & article_titles == expected


def test_article_explorer_human_assessment_saves_once_and_displays_confirmation(tmp_path, monkeypatch):
    app, article_ids = explorer_app(tmp_path, monkeypatch)
    article_id = article_ids["ai"]
    radio_key = f"human-assessment-label-{article_id}"
    score_enabled_key = f"human-assessment-score-enabled-{article_id}"
    score_key = f"human-assessment-score-{article_id}"
    save_key = f"human-assessment-save-{article_id}"

    app.radio(key=radio_key).set_value("Relevant")
    app.checkbox(key=score_enabled_key).check().run(timeout=30)
    with connect(tmp_path / "explorer-test.db") as db:
        assert db.execute("SELECT COUNT(*) FROM article_feedback WHERE article_id=?", (article_id,)).fetchone()[0] == 0
    app.slider(key=score_key).set_value(85).run(timeout=30)
    assert any("Selected numerical score: 85 — Extremely relevant" in item.value for item in app.tabs[1].caption)
    app.button(key=save_key).click().run(timeout=30)
    assert not app.exception
    with connect(tmp_path / "explorer-test.db") as db:
        rows = db.execute("SELECT label,relevance_score FROM article_feedback WHERE article_id=?", (article_id,)).fetchall()
    assert [(row["label"], row["relevance_score"]) for row in rows] == [("relevant", 85)]
    assert any("Human relevance assessment saved" in item.value for item in app.tabs[1].success)

    app.run(timeout=30)
    with connect(tmp_path / "explorer-test.db") as db:
        assert db.execute("SELECT COUNT(*) FROM article_feedback WHERE article_id=?", (article_id,)).fetchone()[0] == 1
    assert all(button.key != save_key for button in app.button)


def test_human_feedback_dashboard_shows_assessment_visualizations(tmp_path, monkeypatch):
    app, article_ids, database_path = feedback_app(tmp_path, monkeypatch)
    with connect(database_path) as db:
        db.execute(
            "INSERT INTO article_feedback(article_id,label,created_at,relevance_score) VALUES(?,?,?,?)",
            (article_ids["eligible-one"], "relevant", "2026-12-30", 82),
        )
    app.run(timeout=30)
    assert not app.exception
    dashboard_captions = [item.value for item in app.tabs[2].caption]
    dashboard_markdown = [item.value for item in app.tabs[2].markdown]
    assert "Categorical assessments" in dashboard_captions
    assert "Numerical relevance scores (scores provided only)" in dashboard_captions
    assert "Human score vs automated relevance score" in dashboard_captions
    assert any("Human versus automated relevance scores" in item for item in dashboard_markdown)
    assert any("Perfect agreement reference line" in item for item in dashboard_markdown)


def test_human_feedback_page_saves_skip_without_score_and_does_not_duplicate_on_rerun(tmp_path, monkeypatch):
    app, article_ids, database_path = feedback_app(tmp_path, monkeypatch)
    article_id = article_ids["eligible-one"]
    namespace = "human-feedback-assessment"
    app.radio(key=f"{namespace}-label-{article_id}").set_value("Skip")
    app.button(key=f"{namespace}-save-{article_id}").click().run(timeout=30)
    assert not app.exception
    with connect(database_path) as db:
        rows = db.execute("SELECT label,relevance_score FROM article_feedback WHERE article_id=?", (article_id,)).fetchall()
    assert [(row["label"], row["relevance_score"]) for row in rows] == [("skip", None)]

    app.run(timeout=30)
    with connect(database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM article_feedback WHERE article_id=?", (article_id,)).fetchone()[0] == 1


def test_human_feedback_records_decisions_and_updates_other_tabs(tmp_path, monkeypatch):
    app, article_ids, database_path = feedback_app(tmp_path, monkeypatch)
    assert not app.exception
    review_tab = app.tabs[2]
    review_options = review_tab.selectbox(key="human-feedback-article").options
    assert set(review_options) == {
        "Review this robotics story · source-a",
        "Review this energy story · source-b",
    }
    selected_id = app.session_state["human-feedback-article"]
    assert selected_id in {article_ids["eligible-one"], article_ids["eligible-two"]}
    assert any("Stored feedback review summary" in item.value for item in review_tab.markdown)

    review_metrics = {metric.label: metric.value for metric in review_tab.metric}
    assert review_metrics["Pending review"] == "2"
    assert review_metrics["Submitted"] == "0"

    form_prefix = f"human-feedback-assessment"
    app.radio(key=f"{form_prefix}-label-{selected_id}").set_value("Relevant")
    app.button(key=f"{form_prefix}-save-{selected_id}").click().run(timeout=30)
    assert not app.exception
    with connect(database_path) as db:
        feedback = db.execute("SELECT article_id,label,relevance_score FROM article_feedback").fetchall()
    assert [(row["article_id"], row["label"], row["relevance_score"]) for row in feedback] == [(selected_id, "relevant", None)]
    review_metrics = {metric.label: metric.value for metric in app.tabs[2].metric}
    overview_metrics = {metric.label: metric.value for metric in app.tabs[0].metric}
    assert review_metrics["Submitted"] == "1"
    assert review_metrics["Relevant"] == "1"
    assert review_metrics["Pending review"] == "1"
    assert overview_metrics["Pending feedback"] == "1"
    assert any("Feedback status: Relevant" in item.value for item in app.tabs[1].caption)

    second_id = next(article_id for article_id in (article_ids["eligible-one"], article_ids["eligible-two"]) if article_id != selected_id)
    second_prefix = f"human-feedback-assessment"
    app.radio(key=f"{second_prefix}-label-{second_id}").set_value("Irrelevant")
    app.checkbox(key=f"{second_prefix}-score-enabled-{second_id}").check().run(timeout=30)
    app.slider(key=f"{second_prefix}-score-{second_id}").set_value(10)
    app.button(key=f"{second_prefix}-save-{second_id}").click().run(timeout=30)
    assert not app.exception
    with connect(database_path) as db:
        feedback = db.execute("SELECT article_id,label,relevance_score FROM article_feedback ORDER BY article_id").fetchall()
    assert {row["article_id"]: (row["label"], row["relevance_score"]) for row in feedback} == {
        selected_id: ("relevant", None),
        second_id: ("irrelevant", 10),
    }
    review_metrics = {metric.label: metric.value for metric in app.tabs[2].metric}
    overview_metrics = {metric.label: metric.value for metric in app.tabs[0].metric}
    assert review_metrics["Submitted"] == "2"
    assert review_metrics["Relevant"] == "1"
    assert review_metrics["Irrelevant"] == "1"
    assert review_metrics["Relevance"] == "50.0%"
    assert overview_metrics["Pending feedback"] == "0"
    assert any("No eligible articles are awaiting feedback" in item.value for item in app.tabs[2].info)


def test_human_feedback_skip_does_not_write_and_empty_queue_is_friendly(tmp_path, monkeypatch):
    app, _article_ids, database_path = feedback_app(tmp_path, monkeypatch)
    app.button(key="human-feedback-skip").click().run(timeout=30)
    assert not app.exception
    with connect(database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM article_feedback").fetchone()[0] == 0
    assert app.tabs[2].selectbox(key="human-feedback-article").value is not None
    app.button(key="human-feedback-skip").click().run(timeout=30)
    assert not app.exception
    with connect(database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM article_feedback").fetchone()[0] == 0
    assert any("skipped the remaining articles" in item.value for item in app.tabs[2].info)

    empty_app, _ids, _empty_database_path = feedback_app(tmp_path, monkeypatch, include_eligible=False, database_name="empty-feedback.db")
    assert not empty_app.exception
    assert any("No eligible articles are awaiting feedback" in item.value for item in empty_app.tabs[2].info)
    assert {metric.label: metric.value for metric in empty_app.tabs[2].metric}["Pending review"] == "0"
