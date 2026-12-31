# Python News Intelligence Pipeline

## 1. Project Overview

This project collects news from configured sources and turns it into structured, explainable market-intelligence data. It combines concurrent crawling, deduplication, topic filtering, classification, relevance scoring, optional article summarisation, SQLite persistence, and daily report generation.

Filtering, classification, and scoring are deterministic local Python rules. Only article summarisation uses the Groq API.

## 2. Key Features

- Concurrent crawling of SPIEGEL and Yahoo Finance with source-specific parsers.
- URL and title normalisation, deduplication, and historical JSON records.
- Explainable keyword filtering, multi-label classification, and 0–100 relevance scores.
- Optional English AI summaries based only on extracted article content.
- SQLite persistence for articles, classifications, scores, and summary results.
- Standalone daily plain-text reports from existing SQLite data.
- SQLite analytics, data-quality checks, CSV exports, and JSON-to-SQLite migration.
- Conservative HTTP 429 handling with saved cooldowns.

## 3. Processing Workflow

```text
Crawl → Normalize and deduplicate → JSON history → Filter → Classify → Score
      → Summarize (optional Groq) → SQLite → Analytics / Reports / Quality / CSV export
```

The crawler history remains in JSON. SQLite stores processed articles and available intelligence results. Filtering affects analysis and notification candidates; crawled articles remain in history and SQLite.

## 4. Architecture

```text
CLI
 ├─ crawler ─ parsers ─ models
 ├─ JSON storage ─ history, snapshots, cooldowns
 └─ filter → classify → score → summarize
                  └─ SQLite database
                       ├─ analytics
                       ├─ daily reporting
                       ├─ quality checks
                       └─ CSV export
```

| Module | Responsibility |
| --- | --- |
| `cli.py`, `__main__.py` | Command-line options and application entry point |
| `config.py` | Source URLs, request settings, local paths, and Groq configuration |
| `crawler.py`, `parsers/` | Concurrent HTTP crawling and source-specific extraction |
| `models.py`, `storage.py` | Article records, normalisation, and versioned JSON history |
| `filtering.py`, `classification.py`, `scoring.py` | Explainable deterministic analysis |
| `summarization.py` | Article-body extraction and optional Groq summarisation |
| `database.py`, `db_migration.py` | SQLite schema, persistence, and JSON migration |
| `analytics.py`, `quality.py`, `export.py` | Reports, validation checks, and CSV output |
| `reporting.py` | Date-filtered plain-text daily reports |
| `notifier.py` | Console notifications for newly discovered relevant headlines |

The root-level Python files are thin compatibility wrappers forwarding to `src/web_intelligence/`.

```mermaid
flowchart TD
    A[Windows Task Scheduler<br/>Daily 08:00] --> B[PowerShell wrapper<br/>scripts/run_daily_pipeline.ps1]
    B --> C[Python News Intelligence Pipeline]
    C --> D[News crawling<br/>SPIEGEL + Yahoo Finance]
    D --> E[Normalize and deduplicate]
    E --> F[Filter and classify]
    F --> G[Relevance scoring]
    G --> H{All sources succeeded?}
    H -->|Yes: exit 0| I[Optional AI summarisation]
    H -->|No, usable source data: exit 2| J[Process successful sources]
    J --> K[Source-coverage warning]
    K --> I
    H -->|No usable data or critical error: exit 1| X[Skip report and email]
    I --> L[JSON crawler state]
    I --> M[SQLite persistence]
    L --> N[Daily report generation<br/>Europe/Berlin]
    M --> N
    N --> O[Gmail SMTP<br/>STARTTLS]
    O --> P[Email with report attachment]
    B --> Q[logs/morning.log<br/>stdout + stderr]
```

For partial success, usable articles from successful sources continue through processing, persistence, report generation, and delivery. The report explicitly lists failed or rate-limited sources.

## 5. Technology Stack

- Python 3.10 or later
- `requests`, `beautifulsoup4`, `groq`, `python-dotenv`, and `tzdata`
- Python standard library: `sqlite3`, `csv`, `concurrent.futures`, `zoneinfo`, and `unittest`
- Optional development dependency: `pytest`

`tzdata` supplies IANA timezone data on Windows so the standard-library `zoneinfo` implementation can use `Europe/Berlin`.

## 6. Installation

### Windows PowerShell

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

### macOS, Linux, or general Python setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

The editable installation makes the package importable and installs the `web-intelligence` and `web-intelligence-migrate` commands. It also installs runtime dependencies, including `tzdata`.

## 7. Configuration

Configuration is read from environment variables. `python-dotenv` loads a local `.env` file when present. Keep `.env` private and untracked.

```dotenv
WEB_INTELLIGENCE_STATE_PATH=./ourfile.json
WEB_INTELLIGENCE_DB_PATH=./data/web_intelligence.db
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=openai/gpt-oss-20b
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `WEB_INTELLIGENCE_STATE_PATH` | Repository-root `ourfile.json` | JSON history, snapshots, and cooldown state |
| `WEB_INTELLIGENCE_DB_PATH` | `data/web_intelligence.db` | SQLite database path |
| `GROQ_API_KEY` | Unset | Enables Groq summarisation |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq model used for summaries |

The Groq key is optional for crawling, filtering, classification, scoring, analytics, quality checks, exports, and daily reports. Without a key, summaries report a controlled failure.

## 8. Usage and Command Reference

### Main pipeline commands

| Command | Description |
| --- | --- |
| `web-intelligence` | Runs one normal pipeline cycle. |
| `python -m web_intelligence` | Equivalent module entry point. |
| `web-intelligence --reprocess-existing` | Runs a crawl and reprocesses stored historical articles. |
| `web-intelligence --reprocess-existing --summary-limit 5` | Reprocesses stored articles and generates up to five summaries. |
| `web-intelligence --reprocess-existing --summary-limit 0` | Reprocesses articles without generating summaries. |

### Reporting commands

| Command | Description |
| --- | --- |
| `python -m web_intelligence --daily-report` | Generates a standalone daily report from existing SQLite data. |

Daily report generation does not crawl websites and does not change normal pipeline behaviour. Reports are saved under `reports/daily_report_YYYY-MM-DD.txt` using the `Europe/Berlin` reporting timezone.

### Database commands

| Command | Description |
| --- | --- |
| `python -m web_intelligence --analytics` | Displays SQLite analytics reports without crawling. |
| `python -m web_intelligence --quality` | Runs read-only SQLite data-quality checks without crawling. |
| `python -m web_intelligence --export` | Exports SQLite data to four UTF-8 CSV files without crawling. |

### Migration commands

| Command | Description |
| --- | --- |
| `python -m web_intelligence.db_migration ourfile.json --database data/web_intelligence.db` | Migrates schema-version-2 JSON state to SQLite. |
| `web-intelligence-migrate ourfile.json --database data/web_intelligence.db` | Equivalent migration entry point. |

Migration reads the JSON source, validates the temporary database, and promotes it after successful validation.

### Development and maintenance commands

| Command | Description |
| --- | --- |
| `python -m unittest discover -s tests -v` | Runs the standard-library test suite. |
| `python -m pytest -v` | Runs the test suite through pytest when installed. |
| `python -m pip list` | Lists installed packages in the active environment. |

## 9. Local Streamlit Dashboard

The optional dashboard provides a local interface for reviewing stored intelligence data and submitting human feedback. Install the dashboard extra in the project virtual environment:

```powershell
python -m pip install -e ".[dashboard]"
```

Launch it from the project root:

```powershell
streamlit run streamlit_app.py
```

The dashboard has three horizontal tabs:

- **Overview & Analytics** shows article totals, successful summaries, pending eligible reviews, collection activity, source and category counts, latest-score distribution, and summary coverage.
- **Article Explorer** searches titles and filters by source, category, latest score, and feedback status. Article details show stored summaries and score explanations when available, with a link to the original article.
- **Human Feedback** lists articles that have both a classification and a relevance score and do not yet have feedback. It displays any stored summary and lets the user mark an article relevant or irrelevant, or skip it without saving a decision. Review counts and feedback statistics refresh after a submission.

The dashboard uses the same SQLite database as the CLI. Set `WEB_INTELLIGENCE_DB_PATH` in `.env` or the process environment to select a different database; otherwise it uses `data/web_intelligence.db`. The existing configuration module loads `.env` before database access. Dashboard reads do not trigger crawling or summary generation.

Feedback is stored in `article_feedback`, linked to the article ID, with a UTC timestamp. The database permits one feedback decision per article; the dashboard does not provide an edit or undo control. Skipped articles remain pending and can be reviewed in a later dashboard session. Summaries are only displayed when already stored by the pipeline.

## 10. Scheduled Automation

The current Windows Task Scheduler task runs the normal pipeline every day at 8:00 AM. It uses the project virtual-environment interpreter, appends output to `logs/morning.log`, and is configured not to start another instance while an existing run is active.

The scheduled task uses the PowerShell wrapper and combined pipeline command, rather than the standalone `--daily-report` command. See the [Windows Task Scheduler guide](docs/windows-task-scheduler.md) for the project-root and logging configuration.

### Implemented end-to-end execution

The PowerShell wrapper `scripts/run_daily_pipeline.ps1` resolves the project root, uses `.venv\\Scripts\\python.exe`, runs the combined pipeline once, and appends stdout and stderr to `logs/morning.log`. The combined Python command is:

```powershell
python -m web_intelligence --run-daily-report --send-email
```

The pipeline uses `Europe/Berlin` for daily report boundaries and writes UTF-8 reports as `reports/daily_report_YYYY-MM-DD.txt`. Gmail SMTP delivery uses environment-based configuration and attaches the generated plain-text report.

| Code | Meaning |
| --- | --- |
| `0` | All configured sources succeeded. |
| `1` | Critical failure or no usable results. |
| `2` | Partial success with usable results and at least one failed source. |

The combined command generates and emails a report for exit codes `0` and `2`. It skips report generation and email for exit code `1`.

The configured 08:00 trigger is separate from the verified on-demand execution performed on December 23, 2026. Verification started the Task Scheduler task manually; it was not the scheduled 08:00 run.

### Verification evidence — December 23, 2026

- The full test suite passed: 86 tests.
- Wrapper exit codes `0`, `1`, and `2` were tested successfully.
- Both stdout and stderr were captured.
- Manual Gmail attachment delivery was verified.
- Task Scheduler was started manually on demand.
- SPIEGEL extracted 152 articles.
- 40 newly discovered articles were processed and persisted.
- Yahoo Finance returned HTTP 429.
- All 40 newly processed articles were rejected by the content filter.
- No classifications, scores, or summaries were produced for those 40 articles.
- A report was generated and emailed successfully.
- The report included a source-coverage warning.
- Task Scheduler returned `0x2`, reflecting partial success.

## 11. Persistence and Database

`ourfile.json` is versioned JSON state containing article history, snapshots, legacy headlines, and source cooldowns. SQLite stores articles, classifications, scores, and available summary results for analytics, reports, quality checks, and exports. The application creates the SQLite parent directory and schema as needed.

The database contains `articles`, `article_classifications`, `article_scores`, `article_summaries`, and `article_feedback` as its main intelligence tables, plus tables for data-quality issues, migrations, snapshots, and rate limits.

## 12. Testing

Install the development dependency with the editable development install, then run:

```bash
python -m unittest discover -s tests -v
python -m pytest -v
```

Tests use synthetic data, saved HTML fixtures, temporary SQLite databases, and mocked HTTP/API clients. They do not require live crawling or Groq requests.

## 13. Limitations

- SPIEGEL and Yahoo Finance selectors can change; requests may fail or return incomplete results.
- HTTP 429 responses are handled with a conservative cooldown; sources can be skipped while their cooldown remains active.
- Paywalls, access restrictions, bot challenges, and expired articles are not bypassed.
- Filtering and classification use keyword rules and can miss relevant stories or accept false positives.
- The [December 23, 2026 filtering investigation](docs/filtering-investigation-2026-12-23.md) documents the observed SPIEGEL rejection behaviour and current scope decision.
- Summarisation requires accessible article text and a configured Groq API key; model availability and output quality vary.
- Daily reports are local UTF-8 plain-text files and can be delivered through the implemented Gmail SMTP integration. Cloud integrations are not implemented.
- The Streamlit dashboard is a local review interface; automated PDF/PowerPoint report generation is not implemented.

## 14. Planned Extensions

The [planned extensions roadmap](docs/PLANNED_EXTENSIONS.md) describes how this prototype can evolve into a more complete market-intelligence solution. Daily report generation, Gmail delivery, and local feedback collection are implemented; cloud warehousing, workflow automation, and assistant integrations remain planned.

Planned sequence:

1. Daily report generation — implemented.
2. Email delivery — implemented for Gmail SMTP with STARTTLS.
3. Snowflake cloud data warehouse.
4. Power BI intelligence dashboard (the local Streamlit dashboard is implemented separately).
5. Power Automate workflow integration.
6. Human feedback (collection and analysis are implemented in the local dashboard and CLI).
7. MCP / ADK assistant integration.

## Data and Git Hygiene

The repository ignores `.env`, JSON state and backups, local SQLite database files, logs, Python caches, virtual environments, and generated exports. Do not commit credentials, `ourfile.json`, database files, logs, or generated reports without deliberately reviewing and sanitising them.
