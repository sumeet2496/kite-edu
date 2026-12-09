"""Daily job for hosts without background threads (PythonAnywhere scheduled task):
sends due reminders and makes a database backup."""
import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KITE_SCHEDULER", "off")

from kite import app as _app  # noqa: E402,F401  (loads .env)
from kite import db, reminders  # noqa: E402

db.init()
sent = reminders.deliver_due()
print("reminders delivered:", sent)
from kite.agent import autopilot  # noqa: E402
print("autopilot runs:", autopilot.daily())
runpy.run_path(str(ROOT / "scripts" / "backup.py"), run_name="__main__")
