-- One-time, run by a database administrator. Supply the password from the secrets manager:
--   psql "$ADMIN_URL" -v app_role=cardiolink_app -v app_password="$APP_DB_PASSWORD" \
--        -f infrastructure/sql/create_app_role.sql
\set ON_ERROR_STOP on
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT',
              :'app_role', :'app_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_role') \gexec
