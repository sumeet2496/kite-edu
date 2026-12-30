"""Start Kite's daily workflow on the local Temporal server.

Run: .venv/bin/python temporal/starter.py
This starts the REAL daily job: the worker can send real WhatsApp reminders to
opted-in students, change Kite data through Autopilot and write a real backup.
"""
import asyncio
import datetime as dt
import os
import sys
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
from temporalio.client import Client
from temporalio.envconfig import ClientConfig


async def main() -> None:
    config = ClientConfig.load_client_connect_config()
    config.setdefault("target_host", "localhost:7233")
    client = await Client.connect(**config)
    day = dt.date.today().isoformat()
    handle = await client.start_workflow(
        workflows.DailyMaintenanceWorkflow.run,
        day,
        id=f"kite-daily-{day}",
        task_queue=workflows.TASK_QUEUE,
    )
    print(f"Started workflow {handle.id}")
    result = await handle.result()
    print("Workflow result:", result)


if __name__ == "__main__":
    asyncio.run(main())
