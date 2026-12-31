"""Local Streamlit shell for the Python News Intelligence dashboard."""

# Import the central configuration first so its .env loading applies to the app.
import web_intelligence.config

import sqlite3
import logging
import threading
from html import escape

import streamlit as st
from web_intelligence.classification import CATEGORY_NAMES
from web_intelligence.analytics import (
    articles_by_category,
    articles_by_source,
    article_categorization_coverage,
    daily_ingestion,
    feedback_assessment_analytics,
    feedback_summary,
    score_distribution,
    summary_coverage,
)
from web_intelligence.database import explore_articles, feedback_article_details, pending_feedback, record_feedback, retry_failed_summary
from web_intelligence.filtering import DEFAULT_TOPIC_KEYWORDS
from web_intelligence.scoring import scoring_methodology
from web_intelligence.cli import run_dashboard_pipeline
from web_intelligence.pipeline_presentation import collection_message, status_label, status_style

LOGGER = logging.getLogger(__name__)
_PIPELINE_LOCK = threading.Lock()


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


@st.dialog("Run pipeline", width="small")
def _show_pipeline_dialog() -> None:
    limit = st.number_input("Maximum summaries", min_value=0, step=1, value=5)
    st.caption("Maximum number of newly collected articles selected for AI summarization, ranked by relevance score.")
    send_email = st.radio("Send execution report email", ["Yes", "No"], index=0)
    st.caption("When enabled, a consolidated report containing the results of this pipeline execution will be sent to the configured email recipient.")
    cancel, start = st.columns(2)
    if cancel.button("Cancel", key="pipeline-cancel"):
        st.rerun()
    if start.button("Start pipeline", key="pipeline-start"):
        st.session_state["pipeline_running"] = True
        try:
            with st.status("Pipeline running", expanded=True) as status:
                if not _PIPELINE_LOCK.acquire(blocking=False):
                    status.update(label="Another pipeline is already running", state="error")
                    st.error("A pipeline execution is already active in this application process.")
                    return
                def report_stage(name: str, outcome: str) -> None:
                    status.write(f"{name.replace('_', ' ').capitalize()}: {outcome}")
                try:
                    result = run_dashboard_pipeline(int(limit), send_email == "Yes", progress=report_stage)
                finally:
                    _PIPELINE_LOCK.release()
                status.update(label="Pipeline finished", state="complete" if result.status == 0 else "error")
            st.session_state["pipeline_last_result"] = result
            st.session_state["pipeline_running"] = False
        except Exception as exc:
            LOGGER.exception("dashboard_pipeline_execution_failed")
            st.session_state["pipeline_running"] = False
            st.error(f"Pipeline execution failed: {exc}")
            return
        st.rerun()


def render_overview() -> None:
    """Render read-only article, summary, and score analytics."""
    pending_articles = pending_feedback()
    sources = articles_by_source()
    categories = articles_by_category()
    activity = daily_ingestion()
    scores = score_distribution()
    summaries = summary_coverage()
    categorization = article_categorization_coverage()
    total_articles = sum(row["article_count"] for row in sources)

    metric_cards = st.columns(5)
    metric_values = (
        ("Total articles", str(total_articles), "Count of distinct article records."),
        ("Successful summaries", str(summaries["success"]), "Successful summary records."),
        ("Pending feedback", str(len(pending_articles)), "Eligible classified and scored articles awaiting review."),
        ("Categorized Articles", str(categorization["categorized"]), "Distinct articles with at least one stored category."),
        ("Uncategorized Articles", str(categorization["uncategorized"]), "Articles with no stored category association."),
    )
    for column, (label, value, help_text) in zip(metric_cards, metric_values):
        with column:
            with st.container(border=True):
                st.metric(label, value, help=help_text)

    st.subheader("Pipeline Execution")
    st.caption("Collect and process the latest news articles.")
    if st.session_state.get("pipeline_running"):
        st.info("Pipeline execution is in progress.")
    result = st.session_state.get("pipeline_last_result")
    if result is not None:
        status_text = status_label(result.status)
        getattr(st, status_style(result.status))(f"Pipeline status: {status_text}")
        message = collection_message(result.status, result.source_failures)
        if message:
            st.warning(message)
        st.write({"Discovered": result.discovered, "New articles": result.new_articles,
                  "Duplicates": result.duplicates, "Selected for summaries": result.selected_for_summary,
                  "Successful summaries": result.successful_summaries, "Failed summaries": result.failed_summaries,
                  "Skipped summaries": result.skipped_summaries, "Email": result.email_status,
                  "Stages": result.stages})
        diagnostics = [f"{source}: {detail}" for source, detail in result.source_failures]
        if result.error:
            diagnostics.append(result.error)
        if diagnostics:
            with st.expander("Execution diagnostics"):
                st.code("\n".join(diagnostics))
    if st.button("Run pipeline", key="run-pipeline", disabled=st.session_state.get("pipeline_running", False)):
        _show_pipeline_dialog()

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
            st.metric("Successful summary rate", coverage, help="Successful summary records divided by all summary records. This rate counts attempts, while the table below shows each categorized article's latest summary status.")
            st.dataframe(
                [
                    {"Status": "Successful", "Count": summaries["success"]},
                    {"Status": "Failed", "Count": summaries["failed"]},
                    {"Status": "Skipped", "Count": summaries["skipped"]},
                    {"Status": "Not tried", "Count": summaries["not_tried"]},
                ],
                hide_index=True,
            )


def render_article_explorer() -> None:
    """Render searchable, read-only article results from the SQLite database."""
    page_size = 20
    sources = [row["source"] for row in articles_by_source()]
    stored_categories = [row["category"] for row in articles_by_category()]
    categories = list(dict.fromkeys(
        [CATEGORY_NAMES.get(topic, topic) for topic in DEFAULT_TOPIC_KEYWORDS] + stored_categories
    ))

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
            methodology = scoring_methodology()
        summary_filter_column, methodology_column = st.columns([8, 1])
        with summary_filter_column:
            selected_summary_status = st.selectbox(
                "Summary status",
                ["All articles", "Successful", "Failed — needs retry", "Not tried"],
                key="article-summary-filter",
            )
        with methodology_column:
            with st.popover("ⓘ", help="Scoring methodology", use_container_width=False):
                st.markdown("**Overview**")
                st.write("The deterministic score adds points for classified categories, distinct matched title keywords, and an industrial-priority bonus.")
                st.markdown("**Category scoring**")
                st.dataframe(
                    [{"Category": category, "Points": points} for category, points in methodology["category_weights"].items()],
                    hide_index=True,
                    use_container_width=True,
                )
                st.markdown("**Keyword scoring**")
                st.write(f"{methodology['keyword_matching']} Each matched keyword contributes {methodology['title_keyword_points']} points, up to {methodology['title_keyword_cap']} points total.")
                st.markdown("**Additional scoring rules**")
                st.write(f"Articles in {', '.join(methodology['industrial_priority_categories'])} categories receive an additional {methodology['industrial_bonus']} points.")
                st.markdown("**Final score calculation**")
                st.write(f"Contributions are added and the result is constrained to {methodology['minimum_score']}–{methodology['maximum_score']}.")
        with feedback_column:
            selected_feedback_status = st.selectbox(
                "Feedback status",
                ["All", "Pending", "Relevant", "Irrelevant", "Skip"],
                key="article-feedback-filter",
            )
    score_range = None if tuple(selected_score_range) == (0, 100) else tuple(selected_score_range)
    filter_values = (search_text, selected_source, selected_category, tuple(selected_score_range), selected_feedback_status, selected_summary_status)
    previous_filter_values = st.session_state.get("article-explorer-filter-values")
    if previous_filter_values is not None and previous_filter_values != filter_values:
        st.session_state["article-explorer-page"] = 1
    st.session_state["article-explorer-filter-values"] = filter_values

    articles = explore_articles(
        search_text=search_text,
        source=None if selected_source == "All" else selected_source,
        category=None if selected_category == "All" else selected_category,
        score_range=score_range,
        feedback_status=selected_feedback_status,
        summary_status=selected_summary_status,
    )
    st.caption(f"{len(articles)} matching article{'s' if len(articles) != 1 else ''}")
    total_pages = max(1, (len(articles) + page_size - 1) // page_size)
    current_page = min(max(st.session_state.get("article-explorer-page", 1), 1), total_pages)
    st.session_state["article-explorer-page"] = current_page
    if not articles:
        st.info("No articles match the current search and filters.")
        return

    previous_column, page_column, next_column = st.columns([1, 2, 1])
    with previous_column:
        st.button("Previous", key="article-explorer-previous", disabled=current_page == 1,
                  on_click=lambda: st.session_state.__setitem__("article-explorer-page", max(1, current_page - 1)))
    with page_column:
        st.caption(f"Page {current_page} of {total_pages}")
    with next_column:
        st.button("Next", key="article-explorer-next", disabled=current_page == total_pages,
                  on_click=lambda: st.session_state.__setitem__("article-explorer-page", min(total_pages, current_page + 1)))

    feedback_colors = {"Relevant": "green", "Irrelevant": "red", "Skip": "blue", "Pending": "gray"}
    start = (current_page - 1) * page_size
    for article in articles[start:start + page_size]:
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
                if article["summary_status"] == "failed":
                    retry_key = f"retry-summary-{article['article_id']}"
                    if st.button("Retry AI summary", key=retry_key, disabled=st.session_state.get("summary_retry_running", False)):
                        st.session_state["summary_retry_running"] = True
                        try:
                            with st.spinner("Retrying AI summary..."):
                                retry_failed_summary(article["article_id"])
                        except (LookupError, ValueError, sqlite3.Error) as exc:
                            LOGGER.exception("article_summary_retry_failed article_id=%s", article["article_id"])
                            st.session_state["summary_retry_error"] = str(exc)
                        except Exception as exc:
                            LOGGER.exception("article_summary_retry_failed article_id=%s", article["article_id"])
                            st.session_state["summary_retry_error"] = str(exc)
                        finally:
                            st.session_state["summary_retry_running"] = False
                        st.rerun()
                retry_error = st.session_state.pop("summary_retry_error", None)
                if retry_error:
                    st.error(f"Summary retry failed: {retry_error}")
                if article["summary_model"]:
                    st.caption(f"Model: {article['summary_model']}")
                if article["summary_error"]:
                    st.warning(f"Summary detail: {article['summary_error']}")

                st.markdown("**Human Relevance Assessment**")
                notice_key = f"human-assessment-notice-{article['article_id']}"
                notice = st.session_state.pop(notice_key, None)
                if notice:
                    st.success(notice)
                if article["feedback_status"] == "Pending":
                    result = _render_human_assessment_form(article["article_id"], "human-assessment")
                    if result:
                        st.session_state[notice_key] = result
                        st.rerun()
                else:
                    st.caption(f"Categorical assessment: {article['feedback_status'].capitalize()}")
                    score = article.get("human_relevance_score")
                    st.caption(f"Human relevance score: {score if score is not None else 'Not provided'}")

                st.markdown("**Score explanation**")
                st.write(article["score_explanation"] or "No score explanation is available.")
                st.link_button("Open original article", article["url"])


def _skip_selected_article() -> None:
    st.session_state["human-feedback-skipped"].add(st.session_state["human-feedback-article"])


def _human_score_interpretation(score: int) -> str:
    if score <= 20:
        return "Not relevant"
    if score <= 40:
        return "Low relevance"
    if score <= 60:
        return "Moderately relevant"
    if score <= 80:
        return "Highly relevant"
    return "Extremely relevant"


def _save_human_assessment(article_id: int, assessment: str, score: int | None) -> str:
    try:
        record_feedback(article_id, assessment.lower(), relevance_score=score)
    except sqlite3.IntegrityError as exc:
        if "article_feedback.article_id" in str(exc):
            return "This article already has an assessment. The existing response was kept."
        LOGGER.exception("human_assessment_persistence_failed article_id=%s", article_id)
        return f"Assessment could not be saved: {exc}"
    except (sqlite3.Error, ValueError) as exc:
        LOGGER.exception("human_assessment_save_failed article_id=%s", article_id)
        return f"Assessment could not be saved: {exc}"
    return "Human relevance assessment saved."


def _render_human_assessment_form(article_id: int, namespace: str) -> str | None:
    assessment = st.radio(
        "Categorical assessment",
        ["Relevant", "Irrelevant", "Skip"],
        horizontal=True,
        key=f"{namespace}-label-{article_id}",
    )
    include_score = st.checkbox(
        "Add numerical relevance score (optional)",
        key=f"{namespace}-score-enabled-{article_id}",
    )
    selected_score = st.slider(
        "Human relevance score",
        min_value=0,
        max_value=100,
        value=50,
        disabled=not include_score,
        key=f"{namespace}-score-{article_id}",
    )
    score = selected_score if include_score else None
    st.caption(
        f"Selected numerical score: {selected_score} — {_human_score_interpretation(selected_score)}"
        if include_score else "Enable the optional score to include it with this assessment."
    )
    submitted = st.button("Save assessment", key=f"{namespace}-save-{article_id}", type="primary")
    return _save_human_assessment(article_id, assessment, score) if submitted else None


def _render_feedback_distribution(rows: list[dict[str, object]], label_key: str, aria_label: str) -> None:
    maximum = max((int(row["count"]) for row in rows), default=0) or 1
    bars = []
    for row in rows:
        label = escape(str(row[label_key]))
        count = int(row["count"])
        width = count * 100 / maximum
        bars.append(
            f'<div style="display:grid;grid-template-columns:5.2rem 1fr 2rem;gap:.45rem;align-items:center;margin:.45rem 0">'
            f'<span style="font-size:.82rem">{label}</span>'
            f'<span style="height:.65rem;background:#253247;border-radius:.4rem;overflow:hidden">'
            f'<span style="display:block;width:{width:.1f}%;height:100%;background:#79a8ff;border-radius:.4rem"></span></span>'
            f'<span style="text-align:right;font-size:.82rem">{count}</span></div>'
        )
    st.markdown(f'<div role="img" aria-label="{escape(aria_label)}">' + "".join(bars) + "</div>", unsafe_allow_html=True)


def _render_feedback_comparison(rows: list[dict[str, int]]) -> None:
    width, height = 220, 170
    left, top, plot_width, plot_height = 30, 10, 175, 125
    grid = []
    for tick in (0, 25, 50, 75, 100):
        x = left + plot_width * tick / 100
        y = top + plot_height * (100 - tick) / 100
        grid.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_height}" stroke="#344256"/>')
        grid.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_width}" y2="{y:.1f}" stroke="#344256"/>')
        grid.append(f'<text x="{x:.1f}" y="148" fill="#b9c3d0" text-anchor="middle" font-size="8">{tick}</text>')
        grid.append(f'<text x="25" y="{y + 3:.1f}" fill="#b9c3d0" text-anchor="end" font-size="8">{tick}</text>')
    grid.append(
        f'<line x1="{left}" y1="{top + plot_height}" x2="{left + plot_width}" y2="{top}" '
        'stroke="#d4dbe5" stroke-width="1.5" stroke-dasharray="5 4" aria-label="Perfect agreement reference line"/>'
    )
    points = []
    for row in rows:
        x = left + plot_width * row["automated_score"] / 100
        y = top + plot_height * (100 - row["human_score"]) / 100
        points.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#79a8ff"/>')
    svg = (
        f'<svg role="img" aria-label="Human versus automated relevance scores" viewBox="0 0 {width} {height}" '
        'style="width:100%;height:auto">'
        + "".join(grid) + "".join(points)
        + f'<text x="{left + plot_width / 2}" y="162" fill="#b9c3d0" text-anchor="middle" font-size="10">Automated relevance score</text>'
        + f'<text x="10" y="{top + plot_height / 2}" fill="#b9c3d0" text-anchor="middle" font-size="10" transform="rotate(-90 10 {top + plot_height / 2})">Human score</text>'
        + '</svg>'
    )
    st.markdown(svg, unsafe_allow_html=True)


def render_human_feedback() -> None:
    """Render the eligible review queue and record explicit user decisions."""
    articles = pending_feedback()
    feedback = feedback_summary()
    assessment_analytics = feedback_assessment_analytics()
    metrics = st.columns(5)
    for column, label, value in zip(
        metrics,
        ("Pending review", "Submitted", "Relevant", "Irrelevant", "Relevance"),
        (
            str(len(articles)),
            str(feedback["total"]),
            str(feedback["relevant"]),
            str(feedback["irrelevant"]),
            f"{feedback['relevance_percentage']:.1f}%",
        ),
    ):
        with column:
            with st.container(border=True):
                st.metric(label, value)

    st.markdown("#### Human feedback insights")
    categorical_column, score_column, comparison_column = st.columns(3)
    with categorical_column:
        st.caption("Categorical assessments")
        _render_feedback_distribution(
            assessment_analytics["categorical_distribution"], "assessment", "Categorical assessment distribution"
        )
    with score_column:
        st.caption("Numerical relevance scores (scores provided only)")
        _render_feedback_distribution(
            assessment_analytics["score_distribution"], "score_range", "Numerical human relevance score distribution"
        )
    with comparison_column:
        st.caption("Human score vs automated relevance score")
        if assessment_analytics["human_vs_automated"]:
            _render_feedback_comparison(assessment_analytics["human_vs_automated"])
        else:
            st.info("No assessments have both a human score and an automated score yet.")

    notice = st.session_state.pop("human-feedback-notice", None)
    if notice:
        st.success(notice)

    if not articles:
        st.info("No eligible articles are awaiting feedback.")
        return

    skipped = st.session_state.setdefault("human-feedback-skipped", set())
    review_articles = [article for article in articles if article["article_id"] not in skipped]
    if not review_articles:
        st.info("You skipped the remaining articles in this review session. They are still pending and will be available again next session.")
        return

    review_by_id = {article["article_id"]: article for article in review_articles}
    article_ids = list(review_by_id)
    selection_key = "human-feedback-article"
    if st.session_state.get(selection_key) not in review_by_id:
        st.session_state[selection_key] = article_ids[0]
    selected_id = st.selectbox(
        "Choose an article to review",
        article_ids,
        format_func=lambda article_id: f"{review_by_id[article_id]['title']} · {review_by_id[article_id]['source']}",
        key=selection_key,
    )
    article = review_by_id[selected_id]
    details = feedback_article_details(selected_id) or {}

    with st.container(border=True):
        st.subheader(article["title"])
        st.caption(f"Source: {article['source']} · Category: {article['category']} · Latest score: {article['score']}")
        st.markdown("**AI summary**")
        if details.get("summary"):
            st.write(details["summary"])
        else:
            st.caption("No stored summary text.")
        if details.get("summary_status"):
            st.caption(f"Summary status: {details['summary_status'].capitalize()}")
        if details.get("summary_model"):
            st.caption(f"Model: {details['summary_model']}")
        if details.get("summary_error"):
            st.warning(f"Summary detail: {details['summary_error']}")
        st.link_button("Open original article", article["url"])

    result = _render_human_assessment_form(selected_id, "human-feedback-assessment")
    if result:
        st.session_state["human-feedback-notice"] = result
        skipped.discard(selected_id)
        st.rerun()
    st.button("Skip this article for now", key="human-feedback-skip", on_click=_skip_selected_article)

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
    render_human_feedback()
