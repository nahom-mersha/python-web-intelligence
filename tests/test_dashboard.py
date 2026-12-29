import ast
from pathlib import Path

import pytest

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

    app = AppTest.from_file(str(app_path)).run()

    assert not app.exception
    assert app.title[0].value == "Python News Intelligence"
    assert [tab.label for tab in app.tabs] == SECTIONS
    assert len(app.sidebar.radio) == 0

    for tab, section, description in zip(app.tabs, SECTIONS, DESCRIPTIONS):
        assert tab.header[0].value == section
        assert tab.caption[0].value == description

    assert not database_path.exists()
