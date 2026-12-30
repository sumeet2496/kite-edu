import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Defaults for Vercel (override any of these in the Vercel dashboard).
os.environ.setdefault("KITE_ENV", "production")
os.environ.setdefault("KITE_DB", "/tmp/kite.db")
os.environ.setdefault("KITE_SCHEDULER", "off")

_vercel_url = os.environ.get("VERCEL_URL", "")
if _vercel_url and not os.environ.get("KITE_PUBLIC_URL"):
    os.environ["KITE_PUBLIC_URL"] = "https://" + _vercel_url.lstrip("https://").lstrip("/")

from kite.app import app  # noqa: E402

__all__ = ["app"]
