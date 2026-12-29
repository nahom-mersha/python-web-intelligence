"""Local Streamlit shell for the Python News Intelligence dashboard."""

# Import the central configuration first so its .env loading applies to the app.
import web_intelligence.config

import streamlit as st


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


st.set_page_config(page_title="Python News Intelligence", page_icon="🧭", layout="wide")
st.title("Python News Intelligence")
st.caption("AI-powered market intelligence")

overview_tab, explorer_tab, feedback_tab = st.tabs(SECTIONS)

for tab, section in zip((overview_tab, explorer_tab, feedback_tab), SECTIONS):
    with tab:
        st.header(section)
        st.caption(SECTION_CONTENT[section]["description"])
        with st.container(border=True):
            st.subheader(SECTION_CONTENT[section]["card_title"])
            st.write(SECTION_CONTENT[section]["card_text"])
