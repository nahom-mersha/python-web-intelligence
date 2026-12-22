# Python News Intelligence Pipeline

A Python pipeline for collecting news from configured sources and turning it into structured, explainable market-intelligence data. It addresses the manual work of tracking headlines across sources by combining concurrent crawling, deduplication, topic filtering, classification and scoring, with optional article summarization.

## Key capabilities

- Concurrent requests to the configured SPIEGEL and Yahoo Finance sources, with source-specific HTML parsers.
- URL and title normalization, deduplication, and historical JSON records.
- Explainable keyword-based content filtering, multi-label classification and relevance scores from 0 to 100.
- Optional Groq summaries based on extracted article text.
- SQLite persistence for articles and available classification, score and summary results.
- JSON-to-SQLite migration, SQL analytics, data-quality checks and CSV exports.
- Conservative HTTP 429 handling that records and respects cooldowns.

Filtering, classification and scoring are deterministic local Python rules. Only summarization uses the Groq API.

## Processing workflow

```text
Crawl → Normalize and deduplicate → JSON history → Filter → Classify → Score
      → Summarize (optional Groq) → SQLite → Analytics / Quality / CSV export
```

The crawler history remains in JSON. SQLite receives processed articles and the intelligence results available for them. Filtering affects analysis and notification candidates; crawled articles are retained in history and stored in SQLite.

## Architecture

```text
CLI
 ├─ crawler ─ parsers ─ models
 ├─ JSON storage ─ history, snapshots, cooldowns
 └─ filter → classify → score → summarize
                  └─ SQLite database
                       ├─ analytics
                       ├─ quality checks
                       └─ CSV export
Migration: schema-v2 JSON → temporary SQLite database → validated promotion
```

Main package modules:

| Module | Responsibility |
| --- | --- |
| `cli.py`, `__main__.py` | Command-line options and application entry point |
| `config.py` | Source URLs, request settings, local paths and Groq configuration |
| `crawler.py`, `parsers/` | Concurrent HTTP crawling and source-specific extraction |
| `models.py`, `storage.py` | Article records, normalization and versioned JSON history |
| `filtering.py`, `classification.py`, `scoring.py` | Explainable deterministic analysis |
| `summarization.py` | Article-body extraction and optional Groq summarization |
| `database.py`, `db_migration.py` | SQLite schema, intelligence persistence and JSON migration |
| `analytics.py`, `quality.py`, `export.py` | Read-only reports, validation checks and CSV output |
| `notifier.py` | Console notifications for newly discovered relevant headlines |

**Compatibility note:** The root-level Python files (`main.py`, `crawler.py`, `parser.py`, `models.py`, `storage.py`, and `notifier.py`) are thin compatibility wrappers that forward to the implementation in `src/web_intelligence/`. They are retained to support the original project entry points and imports.

## Technology stack

- Python 3.10 or later
- `requests` and `beautifulsoup4`
- Groq Python SDK and `python-dotenv`
- Python standard library: `sqlite3`, `csv`, `concurrent.futures`, `unittest`
- Optional development dependency: `pytest`

## Installation

### Windows PowerShell

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

If Python 3.10 is not installed, use another Python version supported by the project (`>=3.10`).

### macOS, Linux, or general Python setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Editable installation makes the `web_intelligence` package importable and installs the `web-intelligence` and `web-intelligence-migrate` console commands. The `[dev]` extra installs pytest; runtime use does not require pytest.

## Configuration

Configuration can be supplied through environment variables. `python-dotenv` loads a local `.env` file when present. Keep `.env` private and untracked.

```dotenv
WEB_INTELLIGENCE_STATE_PATH=./ourfile.json
WEB_INTELLIGENCE_DB_PATH=./data/web_intelligence.db
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=openai/gpt-oss-20b
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `WEB_INTELLIGENCE_STATE_PATH` | Repository-root `ourfile.json` | JSON crawler history and cooldown state |
| `WEB_INTELLIGENCE_DB_PATH` | `data/web_intelligence.db` | SQLite database path |
| `GROQ_API_KEY` | Unset | Enables Groq summarization |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq model used for summaries |

The Groq key is optional for crawling, filtering, classification, scoring, analytics, quality checks and exports. Summarization reports a controlled failure when no key is configured.

## Usage

Run the complete pipeline manually with either command:

```bash
web-intelligence
python -m web_intelligence
```

On Windows, the same pipeline is scheduled to run every morning at 8:00 AM using the project's virtual-environment Python interpreter and Windows Task Scheduler. Output is appended to `logs/morning.log`. Article history remains in JSON, while processed intelligence data is stored in SQLite. The scheduled task is configured not to start another instance while a previous run is still active. See the [Windows Task Scheduler guide](docs/windows-task-scheduler.md) for the setup details.

Run a crawl cycle:

```bash
python -m web_intelligence
```

This fetches available configured sources, updates JSON history, analyzes newly discovered records, persists article and available intelligence results to SQLite, and notifies about relevant new headlines. Partial source failures are reported; successfully fetched sources can still be processed.

Reprocess stored JSON history and summarize up to five top-scoring relevant records:

```bash
python -m web_intelligence --reprocess-existing --summary-limit 5
```

Reprocessing still performs the normal crawl first, then processes the stored historical records. It updates SQLite intelligence results without rewriting JSON article history solely because analysis ran. `--summary-limit 0` disables summaries in reprocessing mode.

Run a specific SQLite operation without crawling:

```bash
python -m web_intelligence --analytics
python -m web_intelligence --quality
python -m web_intelligence --export
```

`--analytics` displays database reports. `--quality` reports data checks. `--export` writes four CSV files. These commands read existing SQLite data; export writes files but does not update the database. Database errors return a non-zero status.

## Persistence and migration

`ourfile.json` is the crawler's versioned JSON state. It contains article history, the latest crawl snapshot, legacy headline data and source cooldowns. The SQLite database stores articles and available intelligence results used by analytics, quality checks and exports. The application creates the SQLite parent directory and schema as needed. Local paths are configurable with the environment variables above.

Migrate schema-version-2 JSON state using either supported entry point:

```bash
python -m web_intelligence.db_migration ourfile.json --database data/web_intelligence.db
web-intelligence-migrate ourfile.json --database data/web_intelligence.db
```

The migration reads the JSON file without changing it, builds a temporary database beside the destination, validates SQLite integrity, then promotes the temporary database. It preserves structured articles, legacy headlines, snapshots and rate limits; malformed and duplicate inputs are recorded as data-quality issues. Migration accepts schema version 2 JSON only. Choose a separate database path or keep a backup before migrating over an existing database; promotion replaces the destination database after successful validation.

## Analytics, quality checks and exports

`--analytics` reports:

1. Article counts by source.
2. Classified article counts by category.
3. Highest-scoring articles, including score, explanation and URL.
4. Summary status counts and success percentage.
5. Daily ingestion counts based on `first_seen_at`.

`--quality` checks for empty titles and URLs, duplicate URLs, out-of-range scores, missing classifications, successful summaries without text, and invalid article timestamps. It reports findings without repairing or deleting records. An empty valid database is handled safely.

`--export` writes UTF-8 CSV files under `exports/` by default:

- `exports/articles.csv`
- `exports/classifications.csv`
- `exports/scores.csv`
- `exports/summaries.csv`

Exports read SQLite only and include headers, including when a table has no rows. The export directory is created automatically.

## AI summarization

For summaries, set `GROQ_API_KEY` and optionally `GROQ_MODEL`. The pipeline fetches visible article text and checks for sufficient meaningful paragraphs, subscription or access messages, bot challenges and common boilerplate before making a Groq request. It does not bypass paywalls or website protections. Summary results, model names, processing timestamps and statuses are stored in SQLite; they are not added to the JSON state file. Failed or inaccessible content does not produce a summary request when it fails local extraction validation.

## Testing

Install the development dependency with the editable development install shown above, then run either test command:

```bash
python -m unittest discover -s tests -v
python -m pytest
```

Tests use synthetic data, saved HTML fixtures and mocked HTTP/API clients; they do not require live crawling or Groq requests.

## Limitations and responsible crawling

- The configured sources are SPIEGEL and Yahoo Finance; source-specific selectors can break when their HTML changes, and requests may fail or return incomplete results.
- HTTP 429 responses are handled with a conservative cooldown and `Retry-After` when supplied. The crawler does not repeatedly retry or attempt to bypass rate limits; a source can be skipped while its saved cooldown remains active.
- Paywalls, access restrictions, bot challenges and expired articles are not bypassed. JavaScript-only pages and inaccessible article bodies may not be extractable.
- Filtering and classification use keyword rules over available article fields. They are explainable but can miss relevant stories or accept false positives.
- Summarization requires accessible article text and a configured Groq API key. Model/API availability and output quality can vary.
- No dashboard, Snowflake integration or Power BI integration is included.

## Data and Git hygiene

The repository ignores `.env`, JSON state and backups, local SQLite database files, logs, Python caches, virtual environments and generated exports. Treat these as local or generated data. Do not commit credentials, `ourfile.json`, its backups, `data/*.db`, or exported CSV files unless you have deliberately reviewed and sanitized them.
