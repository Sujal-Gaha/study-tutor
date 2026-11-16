#!/usr/bin/env python3
"""Reset the Study Tutor SQLite database and storage."""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import sys
from pathlib import Path

from study_tutor.db.database import Database

API_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = API_DIR / "src"
SCRIPTS_DIR = API_DIR / "scripts"

for directory in (SRC_DIR, SCRIPTS_DIR):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))


def _remove_sqlite_files(base_path: Path) -> list[str]:
    """Remove a sqlite database file and any associated -wal and -shm files."""
    removed = []
    for path in (base_path, Path(f"{base_path}-wal"), Path(f"{base_path}-shm")):
        if path.exists():
            path.unlink()
            removed.append(path.name)
    return removed


def clear_data_files(
    data_dir: Path,
    db_path: Path,
    checkpoint_path: Path,
    chroma_path: Path,
) -> None:
    print(f"Resetting Study Tutor data in: {data_dir}")

    removed_files: list[str] = []
    removed_files.extend(_remove_sqlite_files(db_path))
    removed_files.extend(_remove_sqlite_files(checkpoint_path))

    if chroma_path.exists():
        if chroma_path.is_dir():
            shutil.rmtree(chroma_path)
        else:
            chroma_path.unlink()
        removed_files.append(chroma_path.name)

    if removed_files:
        print(f"Removed previous data files: {', '.join(removed_files)}")
    else:
        print("No existing database files to remove.")


async def reset_database(
    data_dir: Path,
    db_path: Path,
    checkpoint_path: Path,
    chroma_path: Path,
    seed: bool,
) -> None:
    clear_data_files(data_dir, db_path, checkpoint_path, chroma_path)

    # Re-initialize clean SQLite schema
    print(f"Initializing clean database schema at: {db_path.name}")
    db = await Database.open(str(db_path))
    await db.close()

    print("Database reset completed successfully.")

    if seed:
        print("\nSeeding default accounts...")
        from seed_users import seed_accounts

        await seed_accounts(db_path)


def main() -> None:
    data_dir = API_DIR / "data"

    env_db = os.environ.get("TUTOR_DATABASE_PATH")
    if env_db:
        db_path = Path(env_db) if Path(env_db).is_absolute() else (API_DIR / env_db)
    else:
        db_path = data_dir / "tutor.db"

    env_ckpt = os.environ.get("TUTOR_CHECKPOINT_PATH")
    if env_ckpt:
        checkpoint_path = (
            Path(env_ckpt) if Path(env_ckpt).is_absolute() else (API_DIR / env_ckpt)
        )
    else:
        checkpoint_path = data_dir / "checkpoints.db"

    env_chroma = os.environ.get("TUTOR_CHROMA_PATH")
    if env_chroma:
        chroma_path = (
            Path(env_chroma)
            if Path(env_chroma).is_absolute()
            else (API_DIR / env_chroma)
        )
    else:
        chroma_path = data_dir / "chroma"

    parser = argparse.ArgumentParser(
        description="Reset the Study Tutor SQLite database and storage."
    )
    parser.add_argument(
        "--db-path",
        default=str(db_path),
        help=f"Path to SQLite database file (default: {db_path})",
    )
    parser.add_argument(
        "--checkpoint-path",
        default=str(checkpoint_path),
        help=f"Path to checkpoint SQLite database file (default: {checkpoint_path})",
    )
    parser.add_argument(
        "--chroma-path",
        default=str(chroma_path),
        help=f"Path to ChromaDB directory (default: {chroma_path})",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Seed initial admin and user accounts after reset",
    )
    clean_args = [arg for arg in sys.argv[1:] if arg != "--"]
    args = parser.parse_args(clean_args)

    asyncio.run(
        reset_database(
            data_dir=data_dir,
            db_path=Path(args.db_path).resolve(),
            checkpoint_path=Path(args.checkpoint_path).resolve(),
            chroma_path=Path(args.chroma_path).resolve(),
            seed=args.seed,
        )
    )


if __name__ == "__main__":
    main()
