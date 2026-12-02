#!/usr/bin/env python3
"""Create .env from .env.example (mode 600) and fill generated local secrets.

Only missing values or placeholders are generated; existing values are never changed.
Secret values are never printed. Standard library only.
"""

from __future__ import annotations

import os
import re
import secrets
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
EXAMPLE = ROOT / ".env.example"
DB_PLACEHOLDER = "change-me-local-dev-only"
PLACEHOLDER = "generate-with-make-env"
GENERATED = {
    "AUTH_SECRET_KEY": lambda: secrets.token_hex(32),
    "SEED_ACCOUNT_PASSWORD": lambda: "dev-seed-" + secrets.token_hex(12),
}


def main() -> int:
    os.umask(0o077)
    if not ENV.exists():
        shutil.copyfile(EXAMPLE, ENV)
        print("Created .env from .env.example")
    ENV.chmod(0o600)
    text = ENV.read_text(encoding="utf-8")
    if DB_PLACEHOLDER in text:
        text = text.replace(DB_PLACEHOLDER, "mm_dev_" + secrets.token_hex(12))
        print("Generated local database password")
    for key, generate in GENERATED.items():
        match = re.search(rf"^{key}=(.*)$", text, flags=re.M)
        if match and match.group(1).strip() not in ("", PLACEHOLDER):
            continue
        value = generate()
        if match:
            text = text[: match.start()] + f"{key}={value}" + text[match.end() :]
        else:
            text = text.rstrip("\n") + f"\n{key}={value}\n"
        print(f"Generated {key}")
    tmp = ENV.with_name(".env.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(ENV)
    print(".env ready (mode 600; secret values not printed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
