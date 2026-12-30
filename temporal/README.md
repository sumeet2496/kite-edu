# Kite daily job as a Temporal workflow

What Temporal does: When a step fails, Temporal retries it. When the process crashes, the workflow resumes from the last saved step instead of starting over. Temporal calls this durable execution, and it is open source (MIT).

## The process

The daily scheduled job in `scripts/daily.py`. Hosts without background threads (for example PythonAnywhere scheduled tasks) run it once a day: it prepares the database, sends due reminders, runs Autopilot for opted-in students, and backs up the database.

File: `scripts/daily.py`

Steps as Temporal activities (wrapped lazily in `temporal/activities.py`):

1. `init_database` calls `kite.db.init()` to create or upgrade the SQLite schema. Retryable failure: the database is briefly locked by the running web server (`sqlite3.OperationalError: database is locked`).
2. `deliver_due_reminders` calls `kite.reminders.deliver_due()` to send due reminders through WhatsApp (or the simulator outbox). Retryable failure: the Meta Cloud API times out or returns an HTTP 5xx.
3. `run_autopilot` calls `kite.agent.autopilot.daily()` to run Autopilot for students who switched it on. Retryable failure: a transient database lock or a temporary read error during the per-student loop.
4. `backup_database` runs `scripts/backup.py` (`main()`) to write a consistent gzipped copy of the SQLite database and mirror new vault files. Retryable failure: the disk is briefly full or the SQLite connection is busy.

## Files

- `temporal/activities.py`: activity wrappers. Each wrapper imports the existing Kite function inside its body, so tests and the workflow need no app dependencies until an activity runs. Activities return plain dicts.
- `temporal/workflows.py`: `DailyMaintenanceWorkflow`. It awaits `workflow.execute_activity` for each step in order, with a `RetryPolicy(maximum_attempts=5)` and a `start_to_close_timeout` above that step's slowest run. The workflow itself only awaits activities, so it stays deterministic: all network, file, database and LLM calls stay in activities.
- `temporal/worker.py`: connects with `Client.connect` from `ClientConfig.load_client_connect_config()` (default `localhost:7233`) and runs a `Worker` on the `kite-daily` task queue.
- `temporal/starter.py`: connects a `Client` and starts `DailyMaintenanceWorkflow` with workflow ID `kite-daily-<date>`. The same workflow ID makes a second start on the same day fail as already started, so the daily job stays idempotent; Temporal deduplicates it.
- `temporal/server.py`: starts a local Temporal dev server (`port=7233`) with its Web UI (`ui=True`, `ui_port=8233`) and stays running until Ctrl+C or SIGTERM. For development only: history stays in memory.
- `temporal/check.py`: isolated test with stand-in activities only. It starts a local dev server (`WorkflowEnvironment.start_local`), runs the real workflow with mock activities under the real names, and has one stand-in that fails once then succeeds.

The app code is unchanged. The Temporal integration lives only in `temporal/` until you wire it in.

## Commands

Install the SDK (Python 3.11+; use the existing `.venv`):

```sh
.venv/bin/python -m pip install --only-binary=:all: temporalio==1.37.0
```

Run the isolated retry test from the project root (uses stand-ins, no real services):

```sh
.venv/bin/python -B temporal/check.py
```

Run the whole daily job through Temporal in three terminals (app dependencies installed in `.venv`):

```sh
.venv/bin/python temporal/server.py     # terminal 1: local server, then open http://localhost:8233
.venv/bin/python temporal/worker.py     # terminal 2: worker
.venv/bin/python temporal/starter.py    # terminal 3: starts the workflow
```

The starter runs the real daily job inside the worker: it can send real WhatsApp reminders to opted-in students, change Kite data through Autopilot, and write a real backup. Run it only against a database you intend to change.

Web UI: http://localhost:8233

Learn to write your own workflow with Temporal's Python tutorials: https://learn.temporal.io/getting_started/python/
