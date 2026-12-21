#!/usr/bin/env bash
# Lint, type-check and test the backend. Tests need the cardiolink_test database.
set -euo pipefail
cd "$(dirname "$0")/../backend"
../.venv/bin/ruff check app tests alembic
../.venv/bin/mypy app
../.venv/bin/python -m pytest -q -p no:warnings --cov
