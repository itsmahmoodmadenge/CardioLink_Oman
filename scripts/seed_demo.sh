#!/usr/bin/env bash
# Seed FICTIONAL DEMO data. Refuses to run in production.
set -euo pipefail
cd "$(dirname "$0")/../backend"
exec ../.venv/bin/python -m app.seed
