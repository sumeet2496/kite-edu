"""Temporal activities for Kite's daily scheduled job (scripts/daily.py).

Each wrapper imports the existing Kite function inside its body, so the Temporal
worker and the tests need no app dependencies until an activity actually runs.
Activities return plain dicts and never carry secrets, hashes or tokens.
"""
import runpy
from pathlib import Path

from temporalio import activity

ROOT = Path(__file__).resolve().parent.parent


@activity.defn
def init_database(day: str | None = None) -> dict:
    from kite import db
    db.init()
    return {"step": "init_database", "ok": True}


@activity.defn
def deliver_due_reminders(day: str | None = None) -> dict:
    from kite import reminders
    sent = reminders.deliver_due()
    return {"step": "deliver_due_reminders", "reminders_sent": sent}


@activity.defn
def run_autopilot(day: str | None = None) -> dict:
    from kite.agent import autopilot
    runs = autopilot.daily()
    return {"step": "run_autopilot", "autopilot_runs": runs}


@activity.defn
def backup_database(day: str | None = None) -> dict:
    try:
        runpy.run_path(str(ROOT / "scripts" / "backup.py"), run_name="__main__")
    except SystemExit as e:
        raise RuntimeError(f"backup script failed: {e.code}") from e
    return {"step": "backup_database", "ok": True}
