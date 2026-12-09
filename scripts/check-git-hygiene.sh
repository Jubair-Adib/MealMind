#!/usr/bin/env bash
# Fails if secrets, local tools, caches, database files or generated artifacts could enter Git.
# Read-only: inspects ignore rules and candidate files; never prints secret values.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
fail=0
err() { echo "  FAIL: $*"; fail=1; }

echo "1) Paths that must be ignored"
must_ignore=(
  .env .env.local .env.production apps/web/.env.local services/api/.env
  .tools/bin/pnpm .cache/npm/x .pnpm-store/v11/x .tmp/x .data/postgres/18/docker/PG_VERSION
  node_modules/x apps/web/node_modules/x .venv/bin/python
  apps/web/.next/x apps/web/.next-e2e/x apps/web/next-env.d.ts apps/web/tsconfig.tsbuildinfo
  .tmp/mail/20261201-x.json .tmp/e2e-mail/x.json .env.tmp
  services/api/src/mealmind_api/__pycache__/x.pyc .pytest_cache/x .mypy_cache/x .ruff_cache/x
  data/raw/survey.csv data/raw/survey/responses_2026-12-07.csv data/processed/features.parquet
  data/processed/survey/du_food_survey_2026_anonymised.csv
  artifacts/models/model.joblib artifacts/reports/metrics.json
  key.pem id_ed25519 secrets/x.key credentials.json service-account.json .npmrc
  db.dump backup.sql.gz playwright-report/index.html test-results/x
)
for p in "${must_ignore[@]}"; do
  git check-ignore -q --no-index "$p" || err "not ignored: $p"
done

echo "2) Paths that must stay committable"
must_track=(.env.example data/raw/.gitkeep data/processed/.gitkeep artifacts/models/.gitkeep
  artifacts/reports/.gitkeep data/synthetic/README.md pnpm-lock.yaml uv.lock
  scripts/tool-locks/pnpm/package-lock.json scripts/tool-locks/uv-requirements.txt)
for p in "${must_track[@]}"; do
  if git check-ignore -q --no-index "$p"; then err "wrongly ignored: $p"; fi
done

echo "3) Committable files (tracked + untracked-not-ignored)"
files=()
while IFS= read -r line; do files+=("$line"); done < <(git ls-files --cached --others --exclude-standard)
for f in "${files[@]}"; do
  [ -f "$f" ] || continue
  case "$f" in
    *.env|.env.*) [ "$f" = ".env.example" ] || err "env file committable: $f" ;;
    *.pem|*.key|*.p12|*.pfx|*id_rsa*|*id_ed25519*) err "key material committable: $f" ;;
    *.joblib|*.pkl|*.pickle|*.dump|*.sqlite|*.db) err "binary artifact/data committable: $f" ;;
  esac
  size=$(wc -c <"$f")
  [ "$size" -le 2000000 ] || err "file larger than 2 MB committable: $f ($size bytes)"
done

echo "4) Secret values from .env must not appear in committable files"
if [ -f .env ]; then
  while IFS='=' read -r key value; do
    case "$key" in *PASSWORD*|*SECRET*|*TOKEN*|*API_KEY*) ;; *) continue ;; esac
    [ -n "$value" ] && [ "${#value}" -ge 8 ] || continue
    for f in "${files[@]}"; do
      [ -f "$f" ] && grep -qF -- "$value" "$f" && err "value of $key found in $f (value not shown)"
    done
  done < <(grep -E '^[A-Z_]+=' .env)
fi

echo "5) Generic secret patterns in committable files"
if grep -nIE '(-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}|npm_[A-Za-z0-9]{36}|xox[baprs]-[A-Za-z0-9-]{10,}|sk-[A-Za-z0-9]{32,})' \
  "${files[@]}" 2>/dev/null; then
  err "secret-like pattern found (see lines above)"
fi

echo "6) Row-level survey responses must not be committable (docs/SURVEY.md §2)"
# Any spreadsheet-like file carrying the survey form's question columns is a response export,
# with or without the name column. Only the aggregate summary JSON may be committed.
for f in "${files[@]}"; do
  [ -f "$f" ] || continue
  case "$f" in
    *.csv|*.tsv|*.xls|*.xlsx|*.ods|*.txt)
      if grep -qiE 'What matters most when choosing a food place|how far is this place from where you normally' "$f"; then
        err "survey response export committable: $f"
      fi ;;
  esac
done

if [ "$fail" -ne 0 ]; then echo "git hygiene: FAILED"; exit 1; fi
echo "git hygiene: OK (${#files[@]} committable files checked)"
