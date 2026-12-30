"""Isolated retry test for the daily workflow. Stand-in activities only: no real
service calls, no account. Run from the project root: python -B temporal/check.py
"""
import asyncio
import os
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _relaunch_in_venv() -> None:
    """Relaunch once with the project .venv interpreter when started elsewhere."""
    venv = ROOT / ".venv"
    if os.path.abspath(sys.prefix) == str(venv):
        return
    exe = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not exe.exists():
        return
    argv = [str(exe)] + (["-B"] if sys.flags.dont_write_bytecode else []) + sys.argv
    os.execv(str(exe), argv)


try:
    import temporalio  # noqa: F401
except ImportError:
    _relaunch_in_venv()
    raise

import workflows
from temporalio import activity
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

TASK_QUEUE = "kite-daily-check"
ATTEMPTS = {"deliver_due_reminders": 0}


@activity.defn(name="init_database")
async def fake_init_database(day: str | None = None) -> dict:
    return {"step": "init_database", "ok": True}


@activity.defn(name="deliver_due_reminders")
async def flaky_deliver_due_reminders(day: str | None = None) -> dict:
    """Fails on its first call, succeeds on the second."""
    ATTEMPTS["deliver_due_reminders"] += 1
    if ATTEMPTS["deliver_due_reminders"] == 1:
        raise RuntimeError("simulated WhatsApp API timeout")
    return {"step": "deliver_due_reminders", "reminders_sent": 2}


@activity.defn(name="run_autopilot")
async def fake_run_autopilot(day: str | None = None) -> dict:
    return {"step": "run_autopilot", "autopilot_runs": 1}


@activity.defn(name="backup_database")
async def fake_backup_database(day: str | None = None) -> dict:
    return {"step": "backup_database", "ok": True}


async def main() -> None:
    async with await WorkflowEnvironment.start_local(
        dev_server_download_version="v1.10.1",
        dev_server_startup_timeout=timedelta(minutes=1),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[workflows.DailyMaintenanceWorkflow],
            activities=[
                fake_init_database,
                flaky_deliver_due_reminders,
                fake_run_autopilot,
                fake_backup_database,
            ],
        ):
            result = await env.client.execute_workflow(
                workflows.DailyMaintenanceWorkflow.run,
                "2026-12-30",
                id="kite-daily-check",
                task_queue=TASK_QUEUE,
            )
        attempts = ATTEMPTS["deliver_due_reminders"]
        assert result["deliver_due_reminders"]["reminders_sent"] == 2, result
        assert attempts == 2, f"expected exactly 2 attempts, got {attempts}"
        print("completion status: completed")
        print("deliver_due_reminders attempts:", attempts)
        print("workflow result:", result)


if __name__ == "__main__":
    asyncio.run(main())
