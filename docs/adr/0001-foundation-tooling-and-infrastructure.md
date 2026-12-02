# ADR 0001 — Foundation tooling and infrastructure choices

- Status: Accepted (Phase 1, 2026-12-01) — within the locked stack; no technology substituted.
- Context: Phase 1 setup under the repository-boundary rule (nothing written outside the repo,
  no global installs) on a machine without pnpm/uv and with an Apple Silicon Docker host.

## Decisions

1. **Repo-local pnpm and uv.** pnpm is installed with `npm install --prefix .tools/pnpm`
   (corepack shipped with the machine's Node had outdated signing keys); uv is installed with
   pip into `.tools/uv-venv`. `scripts/env.sh` sets `pnpm_config_store_dir`, `UV_CACHE_DIR`,
   `PLAYWRIGHT_BROWSERS_PATH`, etc. to repo paths. pnpm 12 reads `pnpm_config_*` env vars
   (not only `npm_config_*`).
2. **GNU Make as the single command interface** spanning pnpm, uv and Docker Compose.
3. **uv workspace** at the repo root (members `services/api`, `ml`) with a single `uv.lock`;
   the root depends on both members so `uv sync` always installs everything.
4. **PostGIS image built from the official `postgres:18` image + PGDG PostGIS package**
   because `postgis/postgis` publishes amd64-only images. Still PostgreSQL + PostGIS via
   Docker Compose as mandated.
5. **Database data bind-mounted to `.data/postgres`** (not a Docker named volume) to keep
   persistent project state inside the repository.
6. **Same-origin API access via Next.js rewrites** (`/api/v1/*` → FastAPI) so future
   HttpOnly session cookies are first-party and no backend URL reaches the client bundle.
   CORS remains configured for direct API access.
7. **Sync SQLAlchemy with psycopg 3** for simplicity; endpoints that touch the DB are sync and
   run in FastAPI's threadpool.
8. **`httpx2`** for Starlette's TestClient (Starlette 1.10 deprecates `httpx` for it).

## Consequences

- New contributors run `make setup`; no global tools beyond Node, Python 3.13 and Docker.
- The DB image is built locally on first `make db-up` (~1 min).
- `make db-reset CONFIRM=1` is the only command that deletes local database data.
