#!/usr/bin/env bash
# One-time setup of Kite on a fresh Ubuntu server (Oracle Cloud Always Free, Google e2-micro, any VPS).
#   git clone <your repo> kite && cd kite && bash deploy/setup.sh your-name.duckdns.org
# Safe to run again: it keeps existing secrets and data and just rebuilds and restarts.
set -euo pipefail
DOMAIN="${1:-}"
cd "$(dirname "$0")"

if [ -z "$DOMAIN" ] && [ -f .env ]; then DOMAIN="$(grep -E '^KITE_DOMAIN=' .env | cut -d= -f2-)"; fi
if [ -z "$DOMAIN" ]; then echo "usage: bash deploy/setup.sh your-domain (e.g. kite-yourname.duckdns.org)"; exit 1; fi

echo "==> Installing Docker (if needed)"
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER" || true
fi
DOCKER="docker"; docker info >/dev/null 2>&1 || DOCKER="sudo docker"

echo "==> Opening ports 80 and 443 on the server firewall"
if command -v ufw >/dev/null && sudo ufw status | grep -q active; then sudo ufw allow 80/tcp; sudo ufw allow 443/tcp; fi
if command -v iptables >/dev/null && sudo iptables -L INPUT -n | grep -q "REJECT"; then  # Oracle's Ubuntu images
  for p in 80 443; do sudo iptables -C INPUT -p tcp --dport $p -j ACCEPT 2>/dev/null || sudo iptables -I INPUT 5 -p tcp --dport $p -j ACCEPT; done
  sudo sh -c 'command -v netfilter-persistent >/dev/null && netfilter-persistent save' || true
fi

echo "==> Writing secrets to deploy/.env (kept on this server only)"
touch .env && chmod 600 .env
setval() { grep -qE "^$1=" .env || echo "$1=$2" >> .env; }
setval KITE_DOMAIN "$DOMAIN"
setval KITE_PUBLIC_URL "https://$DOMAIN"
setval KITE_ADMIN_TOKEN "$(head -c 32 /dev/urandom | base64 | tr -d '/+=\n' | cut -c1-40)"
setval KITE_VAULT_KEY "$(head -c 32 /dev/urandom | base64 | tr '/+' '_-')"
setval KITE_PAYMENTS off
for k in KITE_SMTP_HOST KITE_SMTP_PORT KITE_SMTP_USER KITE_SMTP_PASSWORD KITE_MAIL_FROM GEMINI_API_KEY; do setval "$k" ""; done
mkdir -p data/backups
sudo chown -R 10001:10001 data   # the app runs as uid 10001 inside the container

echo "==> Building and starting Kite"
KITE_DOMAIN="$DOMAIN" $DOCKER compose --env-file .env up -d --build

echo "==> Daily backup at 03:30 (keeps 14 days in deploy/data/backups)"
CRON="30 3 * * * cd $(pwd) && $DOCKER compose exec -T kite python scripts/backup.py >> $(pwd)/backup.log 2>&1"
( crontab -l 2>/dev/null | grep -v 'scripts/backup.py' ; echo "$CRON" ) | crontab -

echo
echo "Done. In a minute Kite will be live at https://$DOMAIN"
echo "Admin console: https://$DOMAIN/admin.html  (admin token: grep KITE_ADMIN_TOKEN $(pwd)/.env)"
echo "Add SMTP settings to $(pwd)/.env for password-reset emails, then run: bash deploy/setup.sh"
