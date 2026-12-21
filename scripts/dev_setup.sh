#!/usr/bin/env bash
# Create a virtualenv, install backend deps, run migrations. Requires PostgreSQL running
# (e.g. `docker compose -f infrastructure/docker-compose.yml up -d db`).
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
.venv/bin/pip install -q -r backend/requirements.lock
[ -f .env ] || { cp .env.example .env; echo "Created .env from .env.example: set the keys."; }
cd backend && ../.venv/bin/alembic upgrade head
echo "Done. Start the API with: scripts/run_api.sh"
