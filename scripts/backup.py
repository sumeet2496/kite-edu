"""Consistent online backup of the Kite SQLite database (safe while the server is running).

    python scripts/backup.py                   # -> $KITE_BACKUP_DIR (default: <db dir>/backups)
    KITE_BACKUP_KEEP=30 python scripts/backup.py

Run it daily (cron or your host's scheduled job) and copy the backup folder off the server,
e.g. to S3/R2/Backblaze with rclone. Keeps the newest KITE_BACKUP_KEEP files (default 14).
"""
import datetime as dt
import gzip
import os
import shutil
import sqlite3
import sys
from pathlib import Path


def main():
    src = os.environ.get("KITE_DB") or str(Path(__file__).resolve().parent.parent / "data" / "kite.db")
    if not os.path.exists(src):
        sys.exit(f"database not found: {src}")
    out_dir = Path(os.environ.get("KITE_BACKUP_DIR") or Path(src).parent / "backups")
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    tmp = out_dir / f"kite-{stamp}.db"
    with sqlite3.connect(src) as a, sqlite3.connect(tmp) as b:
        a.backup(b)  # SQLite online backup API: a consistent snapshot
        b.execute("PRAGMA journal_mode=DELETE")  # a single self-contained file, no -wal/-shm beside it
        ok = b.execute("PRAGMA integrity_check").fetchone()[0]
    for extra in (f"{tmp}-wal", f"{tmp}-shm"):
        if os.path.exists(extra):
            os.remove(extra)
    if ok != "ok":
        tmp.unlink()
        sys.exit(f"integrity check failed: {ok}")
    with open(tmp, "rb") as f, gzip.open(f"{tmp}.gz", "wb") as g:
        shutil.copyfileobj(f, g)
    tmp.unlink()
    keep = int(os.environ.get("KITE_BACKUP_KEEP", "14"))
    for old in sorted(out_dir.glob("kite-*.db.gz"))[:-keep]:
        old.unlink()
    print(f"backup written: {tmp}.gz")
    # uploaded documents: already encrypted and never modified, so mirror new files only
    vault = Path(os.environ.get("KITE_VAULT_DIR") or Path(src).parent / "vault")
    if vault.is_dir():
        dest = out_dir / "vault"
        dest.mkdir(exist_ok=True)
        new = 0
        for f in vault.glob("*.bin"):
            if not (dest / f.name).exists():
                shutil.copy2(f, dest / f.name)
                new += 1
        print(f"documents mirrored: {new} new, {len(list(dest.glob('*.bin')))} in total")


if __name__ == "__main__":
    main()
