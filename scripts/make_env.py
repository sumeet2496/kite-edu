"""Create the .env for a PythonAnywhere (or any single-server) install, with fresh secrets.
    python scripts/make_env.py YOUR_PYTHONANYWHERE_USERNAME
Keeps an existing .env untouched. The database lives outside the code folder, so uploading
a new version of the code never touches student data."""
import secrets
import sys
from pathlib import Path

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parent.parent


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: python scripts/make_env.py YOUR_USERNAME")
    user = sys.argv[1].strip()
    env = ROOT / ".env"
    if env.exists():
        sys.exit(f"{env} already exists; leaving it as it is.")
    data = Path.home() / "kite-data"
    data.mkdir(exist_ok=True)
    env.write_text("\n".join([
        "KITE_ENV=production",
        f"KITE_PUBLIC_URL=https://{user}.pythonanywhere.com",
        f"KITE_DB={data / 'kite.db'}",
        f"KITE_BACKUP_DIR={data / 'backups'}",
        f"KITE_ADMIN_TOKEN={secrets.token_urlsafe(32)}",
        f"KITE_VAULT_KEY={Fernet.generate_key().decode()}",
        "KITE_AUTH_BACKEND=supabase",
        "SUPABASE_URL=", "SUPABASE_PUBLISHABLE_KEY=", "SUPABASE_SECRET_KEY=",
        "KITE_PAYMENTS=off",
        "KITE_SCHEDULER=off",
        "# Optional: password-reset email and Gemini phrasing",
        "KITE_SMTP_HOST=", "KITE_SMTP_PORT=587", "KITE_SMTP_USER=", "KITE_SMTP_PASSWORD=", "KITE_MAIL_FROM=",
        "GEMINI_API_KEY=", ""]))
    env.chmod(0o600)
    print(f"wrote {env}\nstudent data will live in {data}")


if __name__ == "__main__":
    main()
