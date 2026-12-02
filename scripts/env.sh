#!/usr/bin/env bash
# Source this file before running pnpm/uv/npm/python tooling for MealMind:
#   source scripts/env.sh
# It (1) keeps every tool cache, store, state and home directory inside the repository and
# (2) applies the dependency security policy to commands that ignore pnpm-workspace.yaml
# (`pnpm dlx`, `pnpm create`). It only sets environment variables; it writes no files.
# Do not put secrets here: this file is committed.

_MM_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
export MEALMIND_ROOT="$_MM_ROOT"
export PATH="$_MM_ROOT/.tools/bin:$PATH"

# ---- Filesystem boundary: tool caches/state stay in <repo>/.cache, .pnpm-store, .tools ----
export XDG_CACHE_HOME="$_MM_ROOT/.cache"
export npm_config_cache="$_MM_ROOT/.cache/npm"
export npm_config_update_notifier=false
export npm_config_fund=false
export PNPM_HOME="$_MM_ROOT/.cache/pnpm-home"
export pnpm_config_store_dir="$_MM_ROOT/.pnpm-store"
export pnpm_config_cache_dir="$_MM_ROOT/.cache/pnpm"
export pnpm_config_state_dir="$_MM_ROOT/.cache/pnpm-state"
export pnpm_config_global_dir="$_MM_ROOT/.cache/pnpm-global"
export pnpm_config_global_bin_dir="$_MM_ROOT/.cache/pnpm-home/bin"
export pnpm_config_update_notifier=false
export UV_CACHE_DIR="$_MM_ROOT/.cache/uv"
export UV_PYTHON_INSTALL_DIR="$_MM_ROOT/.cache/uv-python"
export UV_TOOL_DIR="$_MM_ROOT/.cache/uv-tools"
export UV_TOOL_BIN_DIR="$_MM_ROOT/.cache/uv-tools/bin"
export UV_PYTHON_PREFERENCE="only-system"
export PIP_CACHE_DIR="$_MM_ROOT/.cache/pip"
export PIP_DISABLE_PIP_VERSION_CHECK=1
export PLAYWRIGHT_BROWSERS_PATH="$_MM_ROOT/.cache/ms-playwright"
export RUFF_CACHE_DIR="$_MM_ROOT/.cache/ruff"
export MYPY_CACHE_DIR="$_MM_ROOT/.cache/mypy"
export NEXT_TELEMETRY_DISABLED=1

# ---- Dependency security policy (mirrors pnpm-workspace.yaml; see CLAUDE.md) ----
# pnpm dlx / pnpm create ignore the project's pnpm-workspace.yaml, so the policy is also
# applied through the environment. 10080 minutes = 7 days.
export pnpm_config_minimum_release_age=10080
export pnpm_config_trust_policy=no-downgrade
export pnpm_config_block_exotic_subdeps=true
# uv: never rewrite uv.lock implicitly (`uv run`/`uv sync` fail if the lock is out of date).
# Approved dependency changes run e.g. `UV_LOCKED=0 uv add <pkg>==<version>` deliberately.
export UV_LOCKED=1

unset _MM_ROOT
