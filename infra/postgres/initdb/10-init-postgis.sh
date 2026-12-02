#!/usr/bin/env bash
# Runs once, on first initialisation of an empty data directory.
# 1. Enables PostGIS in the development database.
# 2. Creates a separate test database (with PostGIS) so tests never touch dev data.
# Alembic migration 0001 also ensures the extension exists (idempotent).
set -euo pipefail

test_db="${POSTGRES_TEST_DB:-mealmind_test}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -c "CREATE EXTENSION IF NOT EXISTS postgis;"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v test_db="$test_db" <<'SQL'
SELECT format('CREATE DATABASE %I', :'test_db')
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'test_db')\gexec
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$test_db" \
  -c "CREATE EXTENSION IF NOT EXISTS postgis;"
