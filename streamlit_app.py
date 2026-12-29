"""Local Streamlit shell for the Python News Intelligence dashboard."""

# Import the central configuration first so its .env loading applies to the app.
import web_intelligence.config

import streamlit as st
from web_intelligence.analytics import (
    articles_by_category,
    articles_by_source,
    daily_ingestion,
    score_distribution,
    summary_coverage,
)
from web_intelligence.database import explore_articles, pending_feedback
from web_intelligence.filtering import DEFAULT_TOPIC_KEYWORDS


SECTIONS = (
    "Overview & Analytics",
    "Article Explorer",
    "Human Feedback",
)

SECTION_CONTENT = {
    "Overview & Analytics": {
        "description": "A clear view of the signals and trends across your intelligence workspace.",
        "card_title": "Your intelligence at a glance",
        "card_text": "Article trends, relevance signals, and feedback insights will come together here.",
    },
    "Article Explorer": {
        "description": "Search, filter, and inspect the articles collected by your intelligence pipeline.",
        "card_title": "Explore the story behind each signal",
        "card_text": "Find an article and review its classification, score, summary, and source.",
    },
    "Human Feedback": {
        "description": "Add human context to article relevance and see feedback progress.",
        "card_title": "Bring your perspective into the loop",
        "card_text": "Review eligible articles and share whether each one is relevant to you.",
    },
}


def _line_chart_spec(dates: list[str], values: list[int]) -> dict[str, object]:
    return {
        "tooltip": {"trigger": "axis", "confine": True},
        "grid": {"left": 56, "right": 28, "top": 24, "bottom": 58, "containLabel": True},
        "xAxis": {
            "type": "category",
            "name": "Date",
            "data": dates,
            "axisLabel": {"rotate": 25},
        },
        "yAxis": {"type": "value", "name": "Articles", "minInterval": 1},
        "series": [
            {
                "name": "Articles",
                "type": "line",
                "data": values,
                "smooth": True,
                "showSymbol": True,
                "lineStyle": {"color": "#4B8DFF", "width": 3},
                "itemStyle": {"color": "#4B8DFF"},
                "areaStyle": {"color": "rgba(75, 141, 255, 0.12)"},
            }
        ],
    }


def _bar_chart_spec(axis_name: str, labels: list[str], values: list[int]) -> dict[str, object]:
    return {
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, "confine": True},
        "grid": {"left": 156, "right": 42, "top": 24, "bottom": 40, "containLabel": True},
        "xAxis": {"type": "value", "name": "Articles", "minInterval": 1},
        "yAxis": {
            "type": "category",
            "name": axis_name,
            "data": labels,
            "inverse": True,
            "axisLabel": {"width": 140, "overflow": "truncate"},
        },
        "series": [
            {
                "name": "Articles",
                "type": "bar",
                "data": values,
                "barMaxWidth": 28,
                "itemStyle": {"color": "#4B8DFF", "borderRadius": [0, 5, 5, 0]},
                "label": {"show": True, "position": "right", "color": "#D7DFEA"},
            }
        ],
    }


def render_overview() -> None:
    """Render read-only article, summary, and score analytics."""
    pending_articles = pending_feedback()
    sources = articles_by_source()
    categories = articles_by_category()
    activity = daily_ingestion()
    scores = score_distribution()
    summaries = summary_coverage()
    total_articles = sum(row["article_count"] for row in sources)

    metric_cards = st.columns(3)
    metric_values = (
        ("Total articles", str(total_articles), "Count of distinct article records."),
        ("Successful summaries", str(summaries["success"]), "Successful summary records."),
        ("Pending feedback", str(len(pending_articles)), "Eligible classified and scored articles awaiting review."),
    )
    for column, (label, value, help_text) in zip(metric_cards, metric_values):
        with column:
            with st.container(border=True):
                st.metric(label, value, help=help_text)

    st.subheader("Collection activity")
    if activity:
        st.echarts_chart(
            _line_chart_spec(
                [row["ingestion_date"] for row in activity],
                [row["article_count"] for row in activity],
            ),
            height=300,
            alt="Articles collected per day",
        )
    else:
        st.info("No article collection activity is available yet.")

    source_column, category_column = st.columns(2)
    with source_column:
        with st.container(border=True):
            st.subheader("Articles by source")
            if sources:
                st.echarts_chart(
                    _bar_chart_spec(
                        "Source",
                        [row["source"] for row in sources],
                        [row["article_count"] for row in sources],
                    ),
                    height=300,
                    alt="Articles by source",
                )
            else:
                st.info("No source data is available yet.")
    with category_column:
        with st.container(border=True):
            st.subheader("Articles by category")
            if categories:
                st.echarts_chart(
                    _bar_chart_spec(
                        "Category",
                        [row["category"] for row in categories],
                        [row["article_count"] for row in categories],
                    ),
                    height=300,
                    alt="Articles by category",
                )
            else:
                st.info("No category data is available yet.")

    st.subheader("Relevance-score distribution")
    score_column, summary_column = st.columns(2)
    with score_column:
        with st.container(border=True):
            st.caption("Each article is counted once using its latest score.")
            if scores:
                st.echarts_chart(
                    _bar_chart_spec(
                        "Latest score range",
                        [row["score_range"] for row in scores],
                        [row["article_count"] for row in scores],
                    ),
                    height=300,
                    alt="Article counts by latest relevance-score range",
                )
            else:
                st.info("No articles are available for score distribution yet.")
    with summary_column:
        with st.container(border=True):
            st.subheader("Summary coverage")
            coverage = f"{summaries['success_percentage']:.1f}%" if summaries["total"] else "—"
            st.metric("Successful summary rate", coverage, help="Successful records divided by all summary records.")
            st.dataframe(
                [
                    {"Status": "Successful", "Count": summaries["success"]},
                    {"Status": "Failed", "Count": summaries["failed"]},
                    {"Status": "Skipped", "Count": summaries["skipped"]},
                ],
                hide_index=True,
            )


def render_article_explorer() -> None:
    """Render searchable, read-only article results from the SQLite database."""
    sources = [row["source"] for row in articles_by_source()]
    stored_categories = [row["category"] for row in articles_by_category()]
    categories = list(DEFAULT_TOPIC_KEYWORDS)
    categories.extend(category for category in stored_categories if category not in DEFAULT_TOPIC_KEYWORDS)

    search_text = st.text_input(
        "Search article titles",
        placeholder="Search by title…",
        key="article-search",
    )
    with st.container(border=True):
        source_column, category_column, score_column, feedback_column = st.columns([1, 1, 2, 1])
        with source_column:
            selected_source = st.selectbox("Source", ["All", *sources], key="article-source-filter")
        with category_column:
            selected_category = st.selectbox("Category", ["All", *categories], key="article-category-filter")
        with score_column:
            selected_score_range = st.slider(
                "Latest relevance score",
                min_value=0,
                max_value=100,
                value=(0, 100),
                key="article-score-filter",
            )
        with feedback_column:
            selected_feedback_status = st.selectbox(
                "Feedback status",
                ["All", "Pending", "Relevant", "Irrelevant"],
                key="article-feedback-filter",
            )

    score_range = None if tuple(selected_score_range) == (0, 100) else tuple(selected_score_range)
    articles = explore_articles(
        search_text=search_text,
        source=None if selected_source == "All" else selected_source,
        category=None if selected_category == "All" else selected_category,
        score_range=score_range,
        feedback_status=selected_feedback_status,
    )
    st.caption(f"{len(articles)} matching article{'s' if len(articles) != 1 else ''}")
    if not articles:
        st.info("No articles match the current search and filters.")
        return

    feedback_colors = {"Relevant": "green", "Irrelevant": "red", "Pending": "gray"}
    for article in articles:
        article_categories = article["categories"] or []
        category_text = ", ".join(article_categories) if article_categories else "Unclassified"
        score_text = str(article["score"]) if article["score"] is not None else "Not scored"
        feedback_status = article["feedback_status"].capitalize()
        with st.container(border=True):
            title_column, score_column, status_column = st.columns([5, 1, 1])
            with title_column:
                st.subheader(article["title"])
                st.caption(f"Source: {article['source']} · Categories: {category_text}")
            with score_column:
                st.caption("Latest score")
                st.write(score_text)
            with status_column:
                st.caption(f"Feedback status: {feedback_status}")
                st.badge(feedback_status, color=feedback_colors[feedback_status])

            with st.expander("Article details"):
                st.markdown("**AI summary**")
                if article["summary"]:
                    st.write(article["summary"])
                else:
                    st.caption("No stored summary text.")
                if article["summary_status"]:
                    st.caption(f"Summary status: {article['summary_status'].capitalize()}")
                if article["summary_model"]:
                    st.caption(f"Model: {article['summary_model']}")
                if article["summary_error"]:
                    st.warning(f"Summary detail: {article['summary_error']}")

                st.markdown("**Score explanation**")
                st.write(article["score_explanation"] or "No score explanation is available.")
                st.link_button("Open original article", article["url"])

st.set_page_config(page_title="Python News Intelligence", page_icon="🧭", layout="wide")
st.title("Python News Intelligence")
st.caption("AI-powered market intelligence")

overview_tab, explorer_tab, feedback_tab = st.tabs(SECTIONS)

with overview_tab:
    st.header("Overview & Analytics")
    st.caption(SECTION_CONTENT["Overview & Analytics"]["description"])
    render_overview()

with explorer_tab:
    st.header("Article Explorer")
    st.caption(SECTION_CONTENT["Article Explorer"]["description"])
    render_article_explorer()

with feedback_tab:
    st.header("Human Feedback")
    st.caption(SECTION_CONTENT["Human Feedback"]["description"])
    with st.container(border=True):
        st.subheader(SECTION_CONTENT["Human Feedback"]["card_title"])
        st.write(SECTION_CONTENT["Human Feedback"]["card_text"])
