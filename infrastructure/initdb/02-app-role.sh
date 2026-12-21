#!/bin/sh
# Local development only: create the least-privilege runtime role.
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -v app_role=cardiolink_app -v app_password="${APP_DB_PASSWORD:-cardiolink_app_dev}" \
  -f /sql/create_app_role.sql
