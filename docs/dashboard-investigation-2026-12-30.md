# Dashboard Investigation — 2026-12-30

## 1. Symptoms and History

The Article Explorer filters appeared not to update the displayed results. The Human Feedback page appeared blank, and the Streamlit running indicator remained visible.

The original database, `data/web_intelligence.db`, contained 454 articles from four stored sources.

Historical commits were tested to narrow down when the problems first appeared:

- `de95671` was the first commit where the interactive Article Explorer filtering problem was observed.
- `6d3b1e4` introduced the Human Feedback dashboard integration.

These tests helped narrow down the investigation but did not, by themselves, establish the final root cause.

## 2. Confirmed Category-Filter Bug

The Article Explorer category dropdown mixed internal topic keys, such as `robotics`, with persisted category labels, such as `Robotics`.

The `explore_articles()` function performs exact category matching in SQL. Therefore, selecting an internal key could return no articles when the database stored the corresponding display label instead.

**Correction:**

- Map configured topics through `CATEGORY_NAMES`.
- Include other category labels already stored in the database, without duplicates.
- Preserve the `All` option.

A regression test was added to select every displayed category and verify both the returned article titles and the result count.

## 3. Database Isolation

The original database contained 454 articles.

To protect the existing data, a timestamped backup was created:

`data/web_intelligence.backup-before-fresh-test-20261230-233540.db`

The backup was verified using SQLite integrity checks and had the same article count as the original database.

The following database files were preserved:

- `data/web_intelligence.db` — original database.
- `data/web_intelligence.backup-before-fresh-test-20261230-233540.db` — backup.
- `data/web_intelligence.checkpoint-20261230.db` — existing checkpoint.

A separate empty test database was also created:

`data/web_intelligence_fresh_test.db`

It was initialized through the application's schema initialization process and contained:

- 10 expected tables.
- 6 named indexes.
- 0 articles.

It also passed SQLite integrity checks.

This allowed the dashboard to be tested with an empty database without modifying the original data.

## 4. Python Import-Path Issue

During branch testing, the `PYTHONPATH` environment variable pointed to an older historical worktree:

`pwi-history-de95671`

As a result, Python imported an outdated version of `database.py`, which did not contain `feedback_article_details`. This caused an `ImportError` when running the Human Feedback dashboard.

Clearing `PYTHONPATH` in the active PowerShell session resolved the incorrect import.

Before launching the application, the imported module path can be checked with:

```powershell
& .\.venv\Scripts\python.exe -B -c "import web_intelligence.database as db; print(db.__file__)"
```

The printed path should end with the current checkout's:

`src\web_intelligence\database.py`

It should not point to a historical worktree.

## 5. Initial Empty-Database Validation

The dashboard was first tested using the fresh database by setting:

```powershell
$env:WEB_INTELLIGENCE_DB_PATH = (Resolve-Path -LiteralPath 'data\web_intelligence_fresh_test.db').Path
```

With the empty database:

- All three dashboard pages rendered.
- Empty-state messages appeared correctly.
- Metrics displayed zero values.
- The application did not remain stuck loading.

The relevant isolated tests passed (32 tests), and `git diff --check` passed.

**Conclusion:** The dashboard could render correctly with an empty database. However, this did not establish that it would work correctly with the original populated database.

## 6. Root-Cause Investigation and Findings

The original database contained 454 articles. During testing with this database:

- Overview & Analytics displayed the correct metrics.
- Article Explorer filters appeared not to update the results.
- Human Feedback appeared blank.
- The Streamlit running indicator remained visible.

A controlled investigation was performed using a disposable copy of the populated database.

The findings were:

- Database queries completed in milliseconds.
- Filter values reached `explore_articles()` correctly.
- SQL filtering returned the expected results.
- The application completed its Streamlit script execution in approximately 2.4 seconds.
- No server exceptions or repeated script executions were observed during the test.

However, the application generated a significantly different amount of UI output:

| Database | Generated UI updates |
|---|---:|
| Empty database | 74 |
| Populated database (454 articles) | Approximately 7,930 |

The first Human Feedback metric was sent near the end of the populated application's UI update sequence.

**Conclusion:**

The investigation pointed most strongly to excessive UI rendering and browser-side processing rather than slow database queries.

The exact browser failure mechanism was not independently established. However, the subsequent pagination implementation resolved the observed problem in the actual browser.

## 7. Pagination Implementation

The main performance improvement was introducing pagination in the Article Explorer.

Instead of generating UI components for every matching article at once, the dashboard now displays **20 articles per page**.

The implementation includes:

- Previous and Next navigation controls.
- Current page and total page count.
- The total number of matching articles.
- Search and filtering before pagination.
- Automatic reset to page 1 when filters change.
- Page-state adjustment when the number of matching articles decreases.
- Preservation of the existing article cards and details expanders.

Only the article UI components for the current page are generated during a run.

Importantly, pagination does not limit the underlying search or filtering to just 20 articles. Users can still access the full matching result set by navigating through the pages.

## 8. Final Validation

The dashboard was tested in the actual browser using the original populated database containing 454 articles.

The following behaviour was confirmed:

- Overview & Analytics works correctly.
- Article Explorer filters update the displayed results.
- Pagination and page navigation work correctly.
- Human Feedback renders correctly.
- The continuous loading problem is no longer observed.

Automated pagination tests cover:

- 0 articles.
- 1 article.
- 20 articles.
- 21 articles.
- 454 articles.
- Navigation between pages.
- Filter changes and pagination reset.

The 52 relevant tests passed, and `git diff --check` passed. Tests used temporary databases, preserving the original database.

## 9. Lessons Learned

1. **Database performance and UI rendering performance are different concerns.** Fast SQL queries do not necessarily mean that the application will render quickly.

2. **Rendering many UI components can be expensive.** Returning 454 records quickly does not mean generating 454 complex article cards is equally cheap.

3. **Streamlit tabs are not automatically lazy-loaded.** Their contents execute during script runs, even when the user is viewing another tab.

4. **Pagination reduces UI rendering workload.** Generating components only for the current page improves the dashboard's responsiveness while preserving access to the full result set.

5. **Python import paths matter.** A stale `PYTHONPATH` can cause Python to import code from an unintended checkout.

6. **Testing with controlled databases is valuable.** Comparing empty and populated databases helps distinguish data-dependent problems from application and rendering issues.

## 10. Current Status and Remaining Work

The dashboard now works with the original 454-article database after the pagination improvement.

The Article Explorer filters, pagination, Overview & Analytics, and Human Feedback page have all been tested successfully.

**Remaining consideration:** Continue monitoring performance as the article database grows. Pagination reduces the number of UI components generated per run, but it does not guarantee unlimited scalability.