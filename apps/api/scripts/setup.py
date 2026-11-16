#!/usr/bin/env python3
"""Set up the API environment: uv sync, .env creation, secure permissions, and JWT secret."""

from __future__ import annotations

import re
import secrets
import subprocess
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent


def setup_env() -> None:
    env_file = API_DIR / ".env"
    example_file = API_DIR / ".env.example"

    print("Syncing Python dependencies with uv...")
    subprocess.run(["uv", "sync"], cwd=API_DIR, check=True)

    if not env_file.exists():
        if example_file.exists():
            print("Creating apps/api/.env from .env.example...")
            env_file.write_text(example_file.read_text())
        else:
            env_file.touch()

    # Restrict permissions: 0o600 so other users cannot read tokens
    env_file.chmod(0o600)

    content = env_file.read_text()
    if not re.search(r"^TUTOR_JWT_SECRET=\S+", content, re.MULTILINE):
        print("Generating secure TUTOR_JWT_SECRET...")
        secret = secrets.token_urlsafe(48)
        with env_file.open("a") as f:
            if content and not content.endswith("\n"):
                f.write("\n")
            f.write(f"TUTOR_JWT_SECRET={secret}\n")

    print("API setup completed successfully.")


if __name__ == "__main__":
    setup_env()
