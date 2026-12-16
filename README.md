# Python Web Intelligence

This project demonstrates a focused Python web-crawling and article-ingestion workflow for market-intelligence automation. It fetches configured news sources concurrently, parses source-specific article links, stores structured history, and reports newly seen headlines.

## Installation

Create a virtual environment and install the package in editable mode:

```bash
python -m venv .venv
python -m pip install -e .
```

For development and testing, install the optional test dependencies:

```bash
python -m pip install -e ".[dev]"
```

## Running

Run one crawl cycle with either:

```bash
python -m web_intelligence
web-intelligence
```

The default state path remains the legacy repository-root `ourfile.json`, so existing local state remains accessible. Override it without changing that file with:

```bash
WEB_INTELLIGENCE_STATE_PATH=/path/to/state.json python -m web_intelligence
```

Local JSON state and backups are intentionally ignored by Git. Legacy headline-only JSON is migrated in memory and preserved in the versioned schema's `legacy_headlines` section when saved.

## Tests

```bash
python -m unittest discover -s tests -v
```

When the development extras are installed, the suite can also be run with:

```bash
python -m pytest
```

Tests use saved HTML fixtures and mocked HTTP responses; they do not depend on live websites.

## Rate limits and limitations

HTTP 429 responses are recorded as a cooldown. `Retry-After` is respected when present, with a conservative minimum cooldown, and no aggressive retries or bypass attempts are made. Existing records for a rate-limited source are preserved.

The current source filtering is deliberately small and is not comprehensive. Website markup can change, and Yahoo Finance may remain unavailable during a cooldown. No classification, relevance scoring, AI summaries, database, or dashboard is included yet.

## Content filtering

Newly crawled records are evaluated using configurable keyword topics and exclusion terms/URL patterns. The rules inspect only article titles and URLs, and return explainable matches such as `robotics` or `excluded term: recipe`. Filtering affects notifications only: every crawled article is still retained in storage and history.

## Multi-label classification

Relevant notification candidates are classified with the same deterministic keyword rules. An article can receive multiple labels, with matched keywords retained as evidence:

```python
from web_intelligence.classification import classify_article

result = classify_article(article_record)
print(result.categories)
print(result.matched_keywords)
```

Classification is local and keyword-based; it uses no NLP model or AI API and does not change stored article records.

## Reprocessing existing articles

Normal execution analyzes only newly discovered articles. To process historical records, use:

```bash
python -m web_intelligence --reprocess-existing --summary-limit 5
```

Reprocessing sorts relevant articles by score and summarizes at most five by default. Use `--summary-limit 0` to disable summaries. Reprocessing does not write historical records merely because they were analyzed.

## Optional Groq summarization

Copy `.env.example` to `.env` and set `GROQ_API_KEY`. The default model is `openai/gpt-oss-20b`; override it with `GROQ_MODEL`. Relevant new articles are scored, processed highest-score first, fetched for visible paragraph text, and summarized in 2–4 sentences. Summaries are not persisted. Missing keys, empty bodies, API failures, and rate limits fail safely without logging credentials.

## Explainable relevance scoring

Relevant new articles receive a deterministic score from 0 to 100. Category weights prioritize industrial automation, robotics, and manufacturing; title keyword matches add evidence points, and an industrial-priority bonus is applied when appropriate. The score and explanation are logged without changing stored records:

```python
from web_intelligence.classification import classify_article
from web_intelligence.scoring import score_article

score = score_article(classify_article(article_record))
print(score.score, score.explanation)
```

## Article extraction limitations

Before a Groq request, extraction prefers article-body containers and validates paragraph length and meaningful text. Subscription walls, access-denied responses, bot challenges, expired pages, cookie notices, and generic boilerplate are rejected locally, so they do not consume API requests. This is a best-effort HTML extractor; paywalled or JavaScript-only content is not bypassed.
