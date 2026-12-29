import ast
from pathlib import Path

import pytest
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
    metric_values = {metric.label: metric.value for metric in app.metric}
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
    if populated:
        assert metric_values["Total articles"] == "3"
        assert metric_values["Successful summaries"] == "1"
        assert metric_values["Pending feedback"] == "1"
        assert len(app.echarts_chart) == 4
        assert "Successful summary rate" in metric_values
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
        assert metric_values["Pending feedback"] == "0"
        assert any("No article collection activity" in element.value for element in app.info)
        assert any("No articles are available for score distribution" in element.value for element in app.info)
        assert len(app.echarts_chart) == 0
