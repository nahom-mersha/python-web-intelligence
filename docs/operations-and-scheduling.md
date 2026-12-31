# Operations and scheduling

## Local preparation

Install the project in `.venv` from the repository root and configure a private `.env`. `GROQ_API_KEY` enables optional AI summaries. Email requires `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_SENDER`, and `EMAIL_RECIPIENT`. The delivery code uses the configured SMTP server with STARTTLS; Gmail was the provider used in the recorded verification. Test the combined command manually before scheduling:

```powershell
.\.venv\Scripts\python.exe -m web_intelligence --run-daily-report --send-email
```

The combined command crawls, processes usable articles, writes a date-filtered daily report using Europe/Berlin boundaries, then delivers it as a plain-text email attachment when email is requested. A standalone `--daily-report` reads stored SQLite data without crawling. Headline notifications and the optional dashboard execution-report email have separate purposes.

## Windows Task Scheduler

The configured schedule is daily at **08:00**. Create a task under the project user with a daily 08:00 trigger and set **Start in** to the project root. Set **If the task is already running** to **Do not start a new instance**. Use this action:

| Field | Value |
| --- | --- |
| Program/script | `powershell.exe` |
| Arguments | `-NoProfile -ExecutionPolicy Bypass -File "<PROJECT_ROOT>\scripts\run_daily_pipeline.ps1"` |
| Start in | `<PROJECT_ROOT>` |

Replace `<PROJECT_ROOT>` with the absolute repository path. The repository's [PowerShell wrapper](../scripts/run_daily_pipeline.ps1) resolves its own project root, selects `.venv\Scripts\python.exe`, creates `logs` when needed, and runs `python -m web_intelligence --run-daily-report --send-email`. It appends UTF-8 stdout, stderr, timestamps, and final status to `logs/morning.log`, then returns the Python exit code. This wrapper is the documented combined scheduled workflow; an older direct `cmd.exe` recipe ran only the base pipeline.

Right-click the task and choose **Run** for an on-demand check, then review Last Run Result, `logs/morning.log`, the report, and expected database/state updates. An on-demand run does not verify that the 08:00 trigger has fired.

## Outcomes and partial success

| Exit code | Meaning | Combined report/email behavior |
| --- | --- | --- |
| 0 | All configured sources succeeded. | Generate and, if requested, email the report. |
| 1 | Critical pipeline failure, no usable result, or failure to generate or deliver the requested daily report. | A pipeline failure skips report and email; a report failure prevents email; an email failure can occur after the report was written. |
| 2 | Partial source success with usable results and successful report delivery when requested. | Process successful sources and generate a report with a source-coverage warning. |

HTTP 429 can place a source on cooldown. The pipeline can continue with usable results from other sources and report partial coverage rather than presenting it as complete collection.

The combined command retains pipeline exit codes 0 and 2 when report generation and any requested email delivery succeed. If report generation or email delivery raises a handled error, it logs the failure and returns 1, including after a partially successful crawl. The generated report may still exist when email delivery fails.

## Recorded verification

On December 23, 2026, an **on-demand** Task Scheduler run returned `0x2`: SPIEGEL extracted 152 articles, 40 new articles were processed and stored, and Yahoo Finance returned HTTP 429. All 40 new records failed the configured content filter, so they produced zero classifications, scores, and summaries. A daily report with a source-coverage warning was generated and delivered as an email attachment. The wrapper's 0, 1, and 2 outcomes, stdout/stderr capture, and Gmail attachment delivery were checked; the test suite then had 86 passing tests. This was historical verification, not evidence of a later scheduled 08:00 run.
