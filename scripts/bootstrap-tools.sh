#!/usr/bin/env bash
# Installs the pinned pnpm and uv CLIs into the repo-local .tools/ directory.
#
# Integrity:
#   - uv:   pip --require-hashes against scripts/tool-locks/uv-requirements.txt (sha256 of every
#           published wheel), wheels only (no source builds), no dependencies.
#   - pnpm: npm ci against scripts/tool-locks/pnpm/package-lock.json (sha512 integrity for pnpm
#           and its platform binaries), with lifecycle scripts disabled.
# Boundary: writes only to <repo>/.tools and <repo>/.cache (see scripts/env.sh). No sudo, no
# global installs, no shell-profile edits, no credentials read or printed.
set -euo pipefail
umask 022

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
# shellcheck source=/dev/null
source scripts/env.sh

die() { echo "bootstrap-tools: $*" >&2; exit 1; }

PNPM_VERSION="$(sed -n 's/.*"packageManager": *"pnpm@\([^"+]*\).*/\1/p' package.json)"
PNPM_LOCK_VERSION="$(sed -n 's/.*"pnpm": *"\([^"]*\)".*/\1/p' scripts/tool-locks/pnpm/package.json)"
UV_VERSION="$(sed -n 's/^uv==\([^ ]*\).*/\1/p' scripts/tool-locks/uv-requirements.txt)"
[ -n "$PNPM_VERSION" ] || die "could not read packageManager from package.json"
[ "$PNPM_VERSION" = "$PNPM_LOCK_VERSION" ] ||
  die "package.json packageManager (pnpm@$PNPM_VERSION) != scripts/tool-locks/pnpm ($PNPM_LOCK_VERSION)"
[ -n "$UV_VERSION" ] || die "could not read uv version from scripts/tool-locks/uv-requirements.txt"

command -v python3 >/dev/null || die "python3 not found"
command -v npm >/dev/null || die "npm (bundled with Node.js) not found"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 13) else 1)' ||
  die "Python >= 3.13 required (found $(python3 --version 2>&1))"

mkdir -p .tools/bin "$UV_CACHE_DIR" "$PIP_CACHE_DIR" "$npm_config_cache"

# ---- uv --------------------------------------------------------------------------------
current_uv="$( [ -x .tools/uv-venv/bin/uv ] && .tools/uv-venv/bin/uv --version | awk '{print $2}' || true)"
if [ "$current_uv" != "$UV_VERSION" ]; then
  rm -rf .tools/uv-venv
  python3 -m venv .tools/uv-venv
  .tools/uv-venv/bin/python -m pip install --quiet --disable-pip-version-check \
    --require-hashes --only-binary=:all: --no-deps \
    -r scripts/tool-locks/uv-requirements.txt
fi
ln -sf ../uv-venv/bin/uv .tools/bin/uv

# ---- pnpm ------------------------------------------------------------------------------
current_pnpm="$( [ -x .tools/pnpm/node_modules/.bin/pnpm ] && .tools/pnpm/node_modules/.bin/pnpm --version 2>/dev/null || true)"
if [ "$current_pnpm" != "$PNPM_VERSION" ] ||
  ! cmp -s scripts/tool-locks/pnpm/package-lock.json .tools/pnpm/package-lock.json; then
  rm -rf .tools/pnpm
  mkdir -p .tools/pnpm
  cp scripts/tool-locks/pnpm/package.json scripts/tool-locks/pnpm/package-lock.json .tools/pnpm/
  npm ci --prefix .tools/pnpm --ignore-scripts --no-audit --no-fund --silent
fi
ln -sf ../pnpm/node_modules/.bin/pnpm .tools/bin/pnpm

echo "uv   $(uv --version)"
echo "pnpm $(pnpm --version)"
