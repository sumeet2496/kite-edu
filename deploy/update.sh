#!/usr/bin/env bash
# Pull the latest code and restart Kite. Data and secrets are kept.
set -euo pipefail
cd "$(dirname "$0")"
git -C .. pull --ff-only
DOCKER="docker"; docker info >/dev/null 2>&1 || DOCKER="sudo docker"
$DOCKER compose exec -T kite python scripts/backup.py || true   # snapshot before every update
$DOCKER compose --env-file .env up -d --build
echo "Updated."
