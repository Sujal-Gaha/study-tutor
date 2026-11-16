#!/usr/bin/env python3
"""Seed admin and user accounts into the Study Tutor SQLite database."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

# Ensure apps/api/src is on the import path if run outside uv
API_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = API_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from study_tutor.auth.passwords import hash_password  # noqa: E402
from study_tutor.clock import utc_now  # noqa: E402
from study_tutor.db.database import Database  # noqa: E402
from study_tutor.db.learners import LearnerRepo  # noqa: E402

# Static credentials defined directly in the file as requested
ACCOUNTS_TO_SEED = [
    {
        "role": "Admin",
        "username": "admin",
        "password": "AdminPassword123!",
    },
    {
        "role": "User",
        "username": "user",
        "password": "UserPassword123!",
    },
]


async def seed_accounts(database_path: Path) -> None:
    print(f"Connecting to database: {database_path}")
    db = await Database.open(str(database_path))
    repo = LearnerRepo(db, utc_now)

    try:
        print("\nSeeding accounts:")
        for account in ACCOUNTS_TO_SEED:
            role = account["role"]
            username = account["username"]
            password = account["password"]
            pw_hash = hash_password(password)

            existing = await repo.get_by_username(username)
            if existing:
                async with db.transaction() as conn:
                    await conn.execute(
                        "UPDATE learners SET password_hash = ? WHERE id = ?",
                        (pw_hash, existing.id),
                    )
                status = f"Updated existing account (id: {existing.id})"
            else:
                created = await repo.create(username, pw_hash)
                status = f"Created new account (id: {created.id})"

            print(f"\n  [{role}]")
            print(f"    Username: {username}")
            print(f"    Password: {password}")
            print(f"    Status:   {status}")

        print("\nAll accounts seeded successfully.\n")
    finally:
        await db.close()


def main() -> None:
    default_db = API_DIR / "data" / "tutor.db"
    env_db = os.environ.get("TUTOR_DATABASE_PATH")
    if env_db:
        p = Path(env_db)
        default_db = p if p.is_absolute() else (API_DIR / p)

    parser = argparse.ArgumentParser(description="Seed initial accounts into Study Tutor database.")
    parser.add_argument(
        "--db-path",
        default=str(default_db),
        help=f"Path to SQLite database file (default: {default_db})",
    )
    args = parser.parse_args()

    target_db = Path(args.db_path).resolve()
    asyncio.run(seed_accounts(target_db))


if __name__ == "__main__":
    main()
