"""Vercel entrypoint.

Vercel's FastAPI preset looks for a top-level ``app`` object in ``app.py`` at the
project root. The real entrypoint stays in ``api/index.py``; this file only
re-exports it so zero-config detection works.
"""
from api.index import app

__all__ = ["app"]
