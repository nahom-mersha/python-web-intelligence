# Dashboard investigation — 2026-12-30

## Symptoms and history

Article Explorer filters appeared not to update results, and Human Feedback appeared to remain loading. Earlier testing used `data/web_intelligence.db`, which held 454 articles from four stored sources. Historical commits were tested to narrow the change: `de95671` was the first commit where the interactive Explorer problem was observed; `d5dd75e` contains the Human Feedback dashboard integration and the later targeted feedback-detail lookup.

## Confirmed category-filter bug

The Explorer dropdown mixed internal topic keys such as `robotics` with persisted category labels such as `Robotics`. `explore_articles()` compares categories exactly in SQL, so selecting the internal key returned no articles stored under the label. The correction maps configured topics through `CATEGORY_NAMES`, includes other stored labels once, and preserves `All`. The regression test selects every displayed category and checks both article titles and result count.

## Database isolation

The original `data/web_intelligence.db` contained 454 articles. A timestamped copy, `data/web_intelligence.backup-before-fresh-test-20261230-233540.db`, was verified with SQLite integrity checks and the same article count. The existing `data/web_intelligence.checkpoint-20261230.db` and original database were preserved. `data/web_intelligence_fresh_test.db` was created through the application's schema initialization; it has the expected 10 tables and 6 named indexes, passes integrity checks, and contains zero articles.

## Python import path

During branch testing, `PYTHONPATH` pointed to the historical `pwi-history-de95671` worktree. Python therefore imported its older `database.py`, which lacks `feedback_article_details`, causing an `ImportError` on the Human Feedback branch. Clearing `PYTHONPATH` in that PowerShell session resolved the wrong-module import. Before launching the app, verify the module path from the intended checkout:

```powershell
& .\.venv\Scripts\python.exe -B -c "import web_intelligence.database as db; print(db.__file__)"
```

The printed path should end in this checkout's `src\web_intelligence\database.py`, not a historical worktree.

## Validation and limits

With `WEB_INTELLIGENCE_DB_PATH` directed to the fresh database, all three dashboard pages rendered. Empty-state messages and zero-valued metrics appeared correctly. The relevant isolated tests passed (32 tests), and `git diff --check` passed.

This establishes that the dashboard renders with an empty database. It does not establish that the original 454-article database works correctly. Article collection and populated-database behaviour still need testing, and the fresh-database result does not explain every possible original loading issue.
