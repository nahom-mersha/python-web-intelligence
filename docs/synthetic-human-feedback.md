# Synthetic human feedback dataset

`data/synthetic/synthetic_human_feedback.csv` contains generated examples for small relevance-classification and score-regression demonstrations. Every row is marked `data_origin=synthetic`; the file is separate from application SQLite data and real feedback.

## Features

- Synthetic titles are passed through the application's existing `classify_article()` function. `categories`, the `category_*` indicators, and `relevant_keyword_count` come from that result.
- `automated_relevance_score` is computed by the existing `score_article()` using that same classification result.
- `industrial_ai_keyword` and `robotics_automation_keyword` are derived from the application's category indicators; they are convenient composites, not independent keyword evidence.
- `market_intelligence_keyword` is derived from the generated title using the dataset's small market-term list. The production application does not currently expose this feature; it is a possible future title-derived feature.
- `human_label` and `human_score` are simulated reviewer targets. `simulated_reviewer_id` identifies one of five simulated reviewer tendencies. `training_eligible` is false for Skip rows.

## Simulation and training

The reviewer simulator uses category indicators, keyword counts, market context, and industrial-AI combinations. It samples separate probabilistic rules for the categorical label and numerical score, with controlled reviewer bias and within-reviewer variation. It does not use automated score to create either target. Skip is sampled at a small rate and has no score.

Application-available inputs represented here are latest automated score, category indicators, and distinct matched-keyword count. Market context is a possible future title-derived feature, not an existing production feature. Article length is omitted because the application's stored article data does not currently provide article-body length.

Use `training_rows(rows, "classification")` or `training_rows(rows, "regression")` to prepare supervised examples; both exclude Skip rows. Generate the default 1,000-row file with:

```powershell
python -m web_intelligence.synthetic_feedback
```

The default seed is `20261231`; `--seed`, `--count`, and `--output` are available for repeatable variants.

## Limitations

All article features are synthetic, even though category extraction and automated scoring use the application's actual functions. Reviewer labels and scores remain simulated and are not real human judgments. The generated titles and feature distribution are simplified, and simulator rules can imprint patterns that a model may learn too easily. Real human feedback is needed for meaningful product evaluation or claims about reviewer agreement.
