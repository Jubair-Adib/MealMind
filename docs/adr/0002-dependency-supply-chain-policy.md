# ADR 0002 — Dependency supply-chain policy and reproducible tooling

- Status: Accepted (Phase 1.1 audit, 2026-12-01). No technology, architecture or dependency
  version was changed.
- Context: the Phase 1 foundation resolved the newest releases of everything, installed the
  pnpm/uv CLIs without pinned hashes, and had no release cooldown, trust policy or build-script
  allow-list. pnpm 12.25.1 supports all of these natively. Policy text: "Dependency security
  policy" in `CLAUDE.md` and `AGENTS.md`.

## Decisions

1. **pnpm policy in `pnpm-workspace.yaml`:** `minimumReleaseAge: 10080` (minutes; verified the
   cutoff is now − 7 days) with `minimumReleaseAgeStrict: true`, `trustPolicy: no-downgrade`,
   `blockExoticSubdeps: true`, `trustLockfile: false`, `strictDepBuilds: true` with an explicit
   `allowBuilds` map, `savePrefix: ""`, `frozenLockfile: true`, `verifyDepsBeforeRun: error`.
   Because `package.json` pins the pnpm version, pnpm 12 fails on unrecognized keys
   (verified), so a typo cannot silently disable the policy.
2. **Existing versions kept.** 100 locked npm entries were younger than 7 days at audit time.
   Re-resolving would have changed versions, so they are listed as exact `name@version`
   `minimumReleaseAgeExclude` entries that all expire on **2026-12-07** (newest publish
   2026-11-29T22:53Z). `pnpm-lock.yaml` resolutions were verified byte-for-byte unchanged.
3. **One reviewed trust exception:** `eslint-import-resolver-typescript@3.10.1` (see the
   comment in `pnpm-workspace.yaml` and docs/PROGRESS.md).
4. **Exact versions** in `apps/web/package.json`, set to the already-locked versions (only
   21 specifier lines in the lockfile changed; no resolved package changed).
5. **Environment-level policy** in `scripts/env.sh` (`pnpm_config_minimum_release_age`,
   `pnpm_config_trust_policy`, `pnpm_config_block_exotic_subdeps`, `UV_LOCKED=1`) and all pnpm
   home/cache/state/global directories redirected into the repo.
6. **Hash-pinned tool bootstrap:** uv via `pip --require-hashes --only-binary=:all: --no-deps`
   (`scripts/tool-locks/uv-requirements.txt`), pnpm via `npm ci --ignore-scripts` from
   `scripts/tool-locks/pnpm/package-lock.json`. Its integrity values were cross-checked
   against `pnpm-lock.yaml` (17/17 match).
7. **Docker:** base image pinned by index digest, PostGIS/GEOS/PROJ/GDAL apt packages pinned
   to exact PGDG versions, `no-new-privileges`, port bound to `127.0.0.1`.
8. **`make audit`** = lockfile policy verification + `pnpm audit` + `uv lock --check` +
   `uv audit` (OSV) + `scripts/check-git-hygiene.sh`.

## Rejected / deferred

- **uv `exclude-newer = "7 days"` in `pyproject.toml`:** supported by uv 0.13.10 (verified
  read-only), but it changes `uv.lock` metadata and would currently reject 6 locked
  packages. Deferred pending approval; the policy requires a manual check meanwhile.
- **Relying on `pnpm dlx` honoring the cooldown:** verified that pnpm 12.25.1 `dlx` installs a
  5-day-old version despite workspace, environment and CLI settings. The policy forbids ad-hoc
  executors instead.

## Consequences

- Adding or updating a dependency is a deliberate act (`--no-frozen-lockfile` / `UV_LOCKED=0`)
  that needs user approval, a ≥ 7-day-old version, and a passing `make audit`.
- After 2026-12-07 the temporary `minimumReleaseAgeExclude` list should be deleted. Confirm
  with `make audit-deps`.
- If PGDG drops a pinned apt version, the image build fails loudly. Update the pins
  deliberately.

## Update — Phase 2 (2026-12-01)

- The deferred **Python 7-day cooldown is now enforced**: `pyproject.toml` sets
  `[tool.uv] exclude-newer = "7 days"` (stored in `uv.lock` as span `P7D`, so the lock does not
  churn daily) with dated `exclude-newer-package` exceptions for the six versions locked in
  Phase 1 (coverage, httpcore2, httpx2, narwhals, pandas, uvicorn), all removable after
  2026-12-08. No resolved version changed; `uv.lock` gained a 12-line `[options]` block.
- New dependency `argon2-cffi==25.1.0` (+3 transitive) added under the policy (see ADR 0004).
- The `shadcn` CLI already locked in `apps/web` is run with `pnpm exec` (never `dlx`) to add
  component source; it added no npm dependencies.
