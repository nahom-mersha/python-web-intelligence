# Architecture and algorithms

## Data flow

The CLI and dashboard reuse the same pipeline orchestration. `crawler.py` requests configured sources concurrently; source-specific parsers extract article records. Normalized titles and URLs support deduplication against JSON history. The JSON state keeps history, snapshots, and source cooldowns. SQLite keeps articles and their available classifications, scores, summaries, and feedback. Reports, analytics, quality checks, exports, and the dashboard use stored records.

```text
SPIEGEL/Yahoo Finance → source parsers → normalize/deduplicate → JSON history
                                         → topic filter → classify → score
                                         → optional Groq summary → SQLite → review/report
```

Collection and intelligence processing have distinct scopes: an article can be stored even when it fails the topic filter. The dashboard's pipeline dialog calls the CLI's shared orchestration; its maximum-summaries setting limits newly collected eligible articles. CLI `--summary-limit` retains its separate reprocessing meaning.

## Filtering and classification

`filtering.evaluate_article()` validates title and URL, applies exclusion terms and URL patterns, then searches title and URL for `DEFAULT_TOPIC_KEYWORDS`. It accepts a record only when at least one configured topic matches. Single-word alphabetical terms use word boundaries; other terms use substring matching. It does not inspect the article body. `classification.classify_article()` uses the shared topic dictionary and maps matched topics to display labels. Several categories may be assigned: Artificial Intelligence, Industrial Automation, Robotics, Manufacturing, Energy Technology, and Engineering Software.

## Explainable relevance scoring

`scoring.score_article()` adds category weights: Artificial Intelligence 15, Industrial Automation 30, Robotics 25, Manufacturing 25, Energy Technology 15, and Engineering Software 15. Each distinct matched keyword found as a case-insensitive substring in the **title** adds 5 points, capped at 20 keyword points. At least one Industrial Automation, Robotics, or Manufacturing category adds a 10-point priority bonus. The combined score is clamped to 0–100. Invalid records and classification errors score zero. The function records contributing factors in a per-article explanation; `scoring_methodology()` exposes rules to the dashboard. Automated scores remain separate from human assessments.

## Summaries, persistence, and cooldowns

Eligible records are ranked by existing relevance logic before optional Groq summarization. Summaries depend on extractable article content and configured `GROQ_API_KEY`/`GROQ_MODEL`; successes, failures, and skipped attempts are stored separately from article and score records. Summary history can contain multiple attempts, and dashboard queries select the latest status per article. Article Explorer permits a manual retry only when the latest attempt failed.

HTTP 429 responses are treated as temporary source rate limits. The pipeline records a cooldown, warns about reduced source coverage, and can continue processing usable results from other sources. It does not bypass paywalls or access restrictions.

## Filtering observation and scope

On December 23, 2026, 40 new SPIEGEL records were stored but none qualified for classification, scoring, or summaries: every title/URL failed with `no configured topic match`. This was expected under the chosen industrial and technology scope. For example, `fabrik` does not match inside `Munitionsfabrik` under word-boundary matching. Broader terms could raise false positives. Aerospace, defence, richer body signals, and German compound-word support remain proposals requiring explicit scope and tests.
