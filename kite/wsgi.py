"""WSGI entry point for hosts that run classic Python web apps (PythonAnywhere free tier).

PythonAnywhere's WSGI file only needs:
    import sys; sys.path.insert(0, "/home/YOURNAME/kite")
    from kite.wsgi import application

Settings come from /home/YOURNAME/kite/.env (loaded by kite.app). Background threads aren't
allowed in these web workers, so reminders are sent by a daily scheduled task instead:
    python /home/YOURNAME/kite/scripts/daily.py
"""
import os

os.environ.setdefault("KITE_SCHEDULER", "off")

from a2wsgi import ASGIMiddleware  # noqa: E402

from .app import app, startup  # noqa: E402

startup()  # WSGI has no lifespan events: prepare the database once per worker (idempotent)
application = ASGIMiddleware(app)
