# Python News Intelligence

## Project Overview

This Python project collects news, applies explainable topic and relevance rules, optionally generates Groq summaries, and stores results for review and reporting. A local Streamlit dashboard supports human assessments.

## Key Features

- Concurrent SPIEGEL and Yahoo Finance collection, normalization, deduplication, and HTTP 429 cooldowns.
- Deterministic keyword filtering, multi-label classification, and explainable 0–100 scoring.
- Optional AI summaries, SQLite analytics, daily reports, CSV export, and email delivery.
- Dashboard search, pagination, summary retry, and categorical or optional numerical human feedback.
- Separate synthetic-feedback data and notebooks for ML demonstrations.

## Processing Workflow

```text
Sources → Crawl → Normalize/deduplicate → JSON history → Filter → Classify → Score
                                                       → Optional summarize → SQLite → Dashboard/reports
```

Collected articles remain in history and SQLite even when the topic filter rejects them for further analysis. See [architecture and algorithms](docs/architecture-and-algorithms.md).

## Technology Stack

Python 3.10+, requests, Beautiful Soup, Groq, python-dotenv, tzdata, and SQLite. Streamlit and pytest are optional dashboard and development dependencies. The synthetic ML notebooks use scikit-learn and PyTorch.

## Installation

From the project root in PowerShell:

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev,dashboard]"
```

On macOS/Linux, create the environment with `python3 -m venv .venv` and use `.venv/bin/python`. Install `.[ml-demo]` separately for the synthetic experiments.

## Configuration

The application loads a local `.env` file when present. Keep it private.

| Variable | Purpose |
| --- | --- |
| `WEB_INTELLIGENCE_STATE_PATH` | JSON history and cooldowns; defaults to `ourfile.json`. |
| `WEB_INTELLIGENCE_DB_PATH` | SQLite path; defaults to `data/web_intelligence.db`. |
| `GROQ_API_KEY`, `GROQ_MODEL` | Optional AI summary access and model. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_SENDER`, `EMAIL_RECIPIENT` | Optional email delivery. |

## Usage and Command Reference

| Command | Purpose |
| --- | --- |
| `python -m web_intelligence` | Run one collection and processing cycle. |
| `python -m web_intelligence --reprocess-existing --summary-limit 5` | Reprocess stored articles; this limit applies to reprocessing. |
| `python -m web_intelligence --run-daily-report --send-email` | Run the pipeline, create a daily report, and send it using SMTP. |
| `python -m web_intelligence --daily-report` | Generate a report from stored data without crawling. |
| `python -m web_intelligence --analytics` | Show database analytics. |
| `python -m web_intelligence --quality` | Run quality checks. |
| `python -m web_intelligence --export` | Export data to CSV. |
| `streamlit run streamlit_app.py` | Start the dashboard. |
| `python -m pytest` | Run tests. |

See [operations and scheduling](docs/operations-and-scheduling.md) for automation and exit codes.

## Dashboard Overview

**Overview & Analytics** shows coverage and activity metrics and a configured pipeline-run dialog. **Article Explorer** filters and pages through stored articles, with summaries, score explanations, and assessment controls. **Human Feedback** provides an eligible review queue, categorical and optional 0–100 assessments, and feedback insights. See [dashboard and human feedback](docs/dashboard-and-human-feedback.md).

## Documentation

- [Architecture and algorithms](docs/architecture-and-algorithms.md)
- [Dashboard, human feedback, and synthetic ML methodology](docs/dashboard-and-human-feedback.md)
- [Operations and scheduling](docs/operations-and-scheduling.md)
- [Roadmap](docs/roadmap.md)
- [Synthetic human-feedback experiment results](docs/synthetic-human-feedback-results.md)

## Limitations

Source selectors, paywalls, and rate limits can restrict collection. Title/URL keyword rules can miss context or German compound words. AI summaries require accessible article content and Groq access. Synthetic ML results describe simulated reviewers, not real reviewer performance. Snowflake, Power BI, Power Automate, and MCP/ADK integration remain planned.
