"""Temporal worker for Kite's daily workflow.

Run: .venv/bin/python temporal/worker.py
"""
import asyncio
import os
import sys
from concurrent.futures import ThreadPoolExecutor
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

import activities
import workflows
from temporalio.client import Client
from temporalio.envconfig import ClientConfig
from temporalio.worker import Worker


async def main() -> None:
    config = ClientConfig.load_client_connect_config()
    config.setdefault("target_host", "localhost:7233")
    client = await Client.connect(**config)
    worker = Worker(
        client,
        task_queue=workflows.TASK_QUEUE,
        workflows=[workflows.DailyMaintenanceWorkflow],
        activities=[
            activities.init_database,
            activities.deliver_due_reminders,
            activities.run_autopilot,
            activities.backup_database,
        ],
        activity_executor=ThreadPoolExecutor(max_workers=4),
    )
    print(f"Worker listening on task queue {workflows.TASK_QUEUE}")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
