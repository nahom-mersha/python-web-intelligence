# Roadmap

The Python pipeline and SQLite database are the current foundation. Extensions should address a concrete need for wider access, integration, or scale.

| Capability | Status | Notes |
| --- | --- | --- |
| Daily report generation | Implemented | Date-filtered plain-text report from stored data. |
| SMTP report delivery | Implemented | Combined pipeline/report/email command and scheduler wrapper; Gmail was verified. |
| Local Streamlit dashboard | Implemented | Overview, Article Explorer, and Human Feedback. |
| Human feedback collection and enhancement | Implemented | Relevant/Irrelevant/Skip plus optional 0–100 score, insights, and comparison. |
| Synthetic feedback ML demonstration | Completed as an experiment | Dataset, Random Forest and PyTorch notebooks, and [results](synthetic-human-feedback-results.md); no production ML integration. |
| Snowflake cloud warehouse | Planned | Centralized historical data when sharing or integration justifies it. |
| Power BI intelligence dashboard | Planned | Interactive reporting on a future shared data layer; distinct from local Streamlit. |
| Power Automate workflows | Planned | Distribute or connect insights to business processes. |
| MCP / ADK assistant | Planned | A conversational interface to project data and defined pipeline tools. |

The intended path is to improve collection and reporting, distribute useful outputs, add shared storage and visualization if needed, connect workflows, and use real human feedback to evaluate relevance. Synthetic assessments illustrate technical feasibility but do not validate reviewer agreement. SQLite remains suitable for the current local prototype; cloud services are not a prerequisite.
