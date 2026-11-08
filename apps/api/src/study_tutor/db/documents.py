from dataclasses import dataclass

import aiosqlite

from study_tutor.clock import Clock, to_iso
from study_tutor.db.database import Database


@dataclass(frozen=True)
class DocumentRecord:
    id: str
    learner_id: str
    filename: str
    size_bytes: int
    chunk_count: int
    created_at: str


def _to_record(row: aiosqlite.Row) -> DocumentRecord:
    return DocumentRecord(
        id=row["id"],
        learner_id=row["learner_id"],
        filename=row["filename"],
        size_bytes=row["size_bytes"],
        chunk_count=row["chunk_count"],
        created_at=row["created_at"],
    )


class DocumentRepo:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def create(
        self, learner_id: str, document_id: str, filename: str, size_bytes: int, chunk_count: int
    ) -> DocumentRecord:
        record = DocumentRecord(
            document_id, learner_id, filename, size_bytes, chunk_count, to_iso(self._clock())
        )
        async with self._db.transaction() as conn:
            await conn.execute(
                "INSERT INTO documents (id, learner_id, filename, size_bytes, chunk_count, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (record.id, learner_id, filename, size_bytes, chunk_count, record.created_at),
            )
        return record

    async def list(self, learner_id: str) -> list[DocumentRecord]:
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT * FROM documents WHERE learner_id = ? ORDER BY created_at DESC, id", (learner_id,)
            )
            rows = await cursor.fetchall()
        return [_to_record(row) for row in rows]

    async def get(self, learner_id: str, document_id: str) -> DocumentRecord | None:
        async with self._db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT * FROM documents WHERE learner_id = ? AND id = ?", (learner_id, document_id)
            )
            row = await cursor.fetchone()
        return _to_record(row) if row else None

    async def delete(self, learner_id: str, document_id: str) -> None:
        async with self._db.transaction() as conn:
            await conn.execute(
                "DELETE FROM documents WHERE learner_id = ? AND id = ?", (learner_id, document_id)
            )

    async def count(self, learner_id: str) -> int:
        async with self._db.transaction() as conn:
            cursor = await conn.execute("SELECT COUNT(*) FROM documents WHERE learner_id = ?", (learner_id,))
            row = await cursor.fetchone()
        return int(row[0]) if row else 0
