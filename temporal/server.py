"""Local Temporal dev server with its Web UI, for development only.

Run: .venv/bin/python temporal/server.py
Then open http://localhost:8233. History stays in memory and is lost on exit.
"""
import asyncio
import os
import signal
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

from temporalio.testing import WorkflowEnvironment


async def main() -> None:
    env = await WorkflowEnvironment.start_local(
        port=7233,
        ui=True,
        ui_port=8233,
        dev_server_download_version="v1.10.1",
        dev_server_startup_timeout=timedelta(minutes=1),
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError):
            pass
    try:
        print("Temporal dev server: http://localhost:7233")
        print("Temporal Web UI: http://localhost:8233")
        await stop.wait()
    finally:
        await env.shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
