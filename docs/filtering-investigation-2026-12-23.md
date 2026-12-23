# Filtering Investigation — 2026-12-23

## Context

During the December 23, 2026 execution, 40 newly discovered SPIEGEL articles were processed. The pipeline reported:

```text
content_filter source=spiegel total=40 accepted=0 rejected=40
Database processing: persisted 40 articles, 0 classifications, 0 scores, 0 summaries.
```

The articles were still collected and persisted. Filtering determines whether downstream classification, scoring, and summarisation are applied.

## Exact rejection reason

All 40 articles received the same filter result:

```text
no configured topic match
```

They were not rejected by malformed-field checks, exclusion terms, or exclusion URL patterns.

## Filtering implementation

The implementation is in `src/web_intelligence/filtering.py`, primarily in:

```python
evaluate_article(article)
```

The function:

1. Verifies that the article, title, and URL are valid.
2. Checks configured exclusion terms and URL patterns.
3. Creates searchable text from the title and URL.
4. Compares that text with `DEFAULT_TOPIC_KEYWORDS`.
5. Returns matching topics and terms when a match exists.
6. Returns `no configured topic match` when no configured topic matches.

Filtering is deterministic and title/URL-based. It does not inspect the article body.

## Current categories

The shared keyword dictionary contains six categories:

- Artificial Intelligence
- Industrial Automation
- Robotics
- Manufacturing
- Energy Technology
- Engineering Software

Classification reuses this same dictionary through `DEFAULT_TOPIC_KEYWORDS`; filtering and classification do not maintain separate keyword definitions.

## Representative rejected titles

The existing database contained examples such as:

| Title | Why it did not match |
| --- | --- |
| `Wieso ich mit 81 noch immer Secondhandklamotten kaufe` | Lifestyle content with no configured industry keyword. |
| `Bundesamt sieht Nachbesserungsbedarf bei digitaler Brieftasche` | `digitale Brieftasche` is not one of the configured engineering-software or AI terms. |
| `Diese Apps helfen bei der Weihnachts-Bahnreise` | `Apps` is intentionally not a keyword because it is too broad. |
| `Selenskyj meldet Volltreffer mit heimisch produzierter Rakete FP-7` | No aerospace, defence, or rocket category is configured. |
| `Erstmals beide Raketenstufen bei Starship-Test aufgefangen` | No configured space-technology keyword. |
| `Mehr als 70 Menschen wegen Masern in Quarantäne` | Medical and public-health content is outside the configured scope. |

Another example was:

```text
Russische Drohnen könnten Explosion in Munitionsfabrik ausgelöst haben
```

The configured single-word keyword `fabrik` did not match the compound word `Munitionsfabrik` because single-word terms use word-boundary matching. This is a known German compound-word limitation, not an unexplained rejection.

## Representative matching headline

This headline is recognised by the current rules:

```text
OpenAI entwickelt neue KI für industrielle Produktion
```

It matches terms including `ki`, `produktion`, and `industrielle produktion`, so it is classified under Artificial Intelligence and Manufacturing.

## Collection versus intelligence processing

Collection and intelligence processing are separate stages:

- Crawling extracts candidate articles from configured sources.
- JSON state and SQLite retain crawled article records.
- Filtering selects articles relevant to the configured market-intelligence scope.
- Classification, scoring, and summarisation run only for accepted articles.

Therefore, persisting 40 articles with zero classifications, scores, and summaries is consistent with the pipeline design. The articles were not lost; they simply did not qualify for downstream intelligence processing under the current rules.

## Assessment

The observed behaviour is expected filtering behaviour rather than an identified implementation bug. The 40 headlines were mostly general politics, sports, culture, lifestyle, health, and unrelated technology stories. The current filter is intentionally focused on industrial and technology topics.

The investigation did identify coverage limitations:

- German compound words such as `Munitionsfabrik` may not match component keywords such as `fabrik`.
- Aerospace, defence technology, and general science are not current categories.
- Title/URL-only matching can miss relevant context present only in article text.

### Decision: Keep the current filtering scope unchanged.

Broadening keywords without first defining the desired market scope would risk false positives. Terms such as `technology`, `digital`, `Apps`, or unrestricted `fabrik` matching could accept large amounts of unrelated content.

## Future proposals

These are proposals, not implemented changes:

1. Define whether aerospace, defence, science, or digital infrastructure belong in the project’s market-intelligence scope.
2. Add narrowly selected category keywords only after that scope is agreed.
3. Investigate German compound-word handling separately, with explicit tests for desired matches and false positives.
4. Consider richer article-body signals only if title/URL filtering remains insufficient, while preserving explainable deterministic behaviour.

No filtering rules, crawler code, database schema, or production behaviour were changed as part of this investigation.
