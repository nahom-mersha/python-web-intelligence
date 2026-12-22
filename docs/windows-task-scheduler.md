# Windows Task Scheduler

Windows Task Scheduler runs the existing one-cycle pipeline at a fixed time, so the project does not need a Python scheduling library or a process that stays running all day.

## Prerequisites

Before creating the task:

- Create and test the project's `.venv` virtual environment.
- Install the project dependencies with `python -m pip install -e ".[dev]"`.
- Configure the local `.env` file, including `GROQ_API_KEY` if AI summaries are wanted.
- Confirm that `python -m web_intelligence` completes successfully from the project directory.

## Create the task

Open **Task Scheduler**, choose **Create Task**, and give the task a name such as `Python Web Intelligence - Morning Run`.

On the **General** tab:

- Select **Run only when user is logged on**.
- Use the current user account.

On the **Triggers** tab, create a trigger with:

- Begin the task: **On a schedule**
- Schedule: **Daily**
- Start: **8:00 AM**

On the **Actions** tab, create an action with these values:

Program/script:

```text
C:\Windows\System32\cmd.exe
```

Arguments:

```text
/c ""<PROJECT_ROOT>\.venv\Scripts\python.exe" -m web_intelligence >> "<PROJECT_ROOT>\logs\morning.log" 2>&1 & exit /b %ERRORLEVEL%"
```

Start in:

```text
<PROJECT_ROOT>
```

Replace every `<PROJECT_ROOT>` with the actual project directory, for example:

```text
C:\AAA The Folder\Your Projects\python-web-intelligence\python-web-intelligence
```

The `logs` directory must exist before the task runs. The command uses the project's virtual-environment interpreter, so it uses the same installed dependencies and package configuration as a manual run.

## Output and logs

`>>` appends standard output to `logs\morning.log`, and `2>&1` appends error output to the same file. The application configures its output as UTF-8, so German titles and Unicode characters in AI-generated summaries are retained in the log.

The log includes crawler status, filtering and scoring results, summary results, new relevant headline notifications, and warnings such as partial crawl failures. Open `logs\morning.log` in an editor that supports UTF-8 to inspect previous runs.

The pipeline stores article history, snapshots and cooldown information in the JSON state file. It stores processed articles and available classifications, scores and summaries in SQLite.

## Prevent overlapping runs

On the task's **Settings** tab, set **If the task is already running, then the following rule applies** to **Do not start a new instance**. A run can take time while crawling sources or requesting summaries. Preventing overlap avoids concurrent writes, duplicate notifications, and repeated summary requests.

## Test the task

Right-click the task and choose **Run**. Wait for the process to finish, then check:

- The task's **Last Run Result** is `0x0`.
- `logs\morning.log` contains a new run.
- The JSON state file and SQLite database have been updated as expected.

The configured external sources may occasionally return HTTP 429 rate-limit responses. The pipeline records a cooldown, reports the affected source, and continues processing sources that were fetched successfully.
