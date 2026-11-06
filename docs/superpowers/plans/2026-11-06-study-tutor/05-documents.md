# Phase 5 — Part 2: Document-grounded study material (Tasks 26–29)

Read `00-index.md` first. This phase depends on Tasks 1–25. It plugs into the seams Part 1 left: `LessonRequest.sources`, `SourceChunk`, the no-op `retrieve` node, `TopicStartedEvent.sources` and `LessonView`'s source list.

Design decisions:
- ChromaDB is used directly (`chromadb.PersistentClient`) with one collection per learner, named `learner-<learner_id>`. Isolation is structural, not just a metadata filter. Telemetry is disabled.
- Embeddings use LangChain's `Embeddings` interface: `OllamaEmbeddings` in the app and `DeterministicFakeEmbedding` in tests.
- Uploads accept `.pdf`, `.md` and `.txt` up to `TUTOR_MAX_UPLOAD_MB`. Text is split with `RecursiveCharacterTextSplitter` (1000 characters, 150 overlap), with at most 300 chunks per document.
- Resetting progress keeps documents. They are study material, not progress. Deleting the account removes them.
- If retrieval fails (embedding model unavailable), the advance fails with an `error` event, as with any other model failure, and "Try again" resumes at `retrieve`.

---

### Task 26: Text extraction, chunking and the documents table

**Files:**
- Modify: `apps/api/pyproject.toml` (via `uv add chromadb langchain-text-splitters pypdf python-multipart`)
- Create: `apps/api/src/study_tutor/documents/__init__.py` (empty)
- Create: `apps/api/src/study_tutor/documents/parsing.py`
- Create: `apps/api/src/study_tutor/documents/chunking.py`
- Create: `apps/api/src/study_tutor/db/documents.py`
- Modify: `apps/api/src/study_tutor/db/schema.py` (append the `documents` table)
- Create: `apps/api/tests/documents/pdf.py` (test helper)
- Test: `apps/api/tests/documents/test_parsing.py`, `apps/api/tests/documents/test_chunking.py`, `apps/api/tests/db/test_documents.py`

**Interfaces:**
- Consumes: `InvalidInputError`, `Database`, `Clock`.
- Produces:
  - `parsing.safe_filename(name: str | None) -> str` (basename only, at most 200 characters, `"document"` if empty), `parsing.extract_text(filename: str, data: bytes) -> str`. It raises `InvalidInputError` for an unsupported extension, an encrypted or unreadable PDF, non-UTF-8 text, or no extractable text.
  - `chunking.CHUNK_SIZE = 1000`, `CHUNK_OVERLAP = 150`, `MAX_CHUNKS = 300`, `split_text(text: str) -> list[str]` (raises `InvalidInputError` above `MAX_CHUNKS`).
  - `DocumentRecord(id, learner_id, filename, size_bytes, chunk_count, created_at)`; `DocumentRepo(db, clock)` with `create(learner_id, document_id, filename, size_bytes, chunk_count) -> DocumentRecord`, `list(learner_id) -> list[DocumentRecord]` (newest first), `get(learner_id, document_id) -> DocumentRecord | None`, `delete(learner_id, document_id) -> None`, `count(learner_id) -> int`.
  - Test helper `tests/documents/pdf.py: make_pdf(text: str) -> bytes` (verified with pypdf 7).

- [ ] **Step 1: Add dependencies**

Run: `cd apps/api && uv add chromadb langchain-text-splitters pypdf python-multipart`
Expected: resolves (verified: chromadb 1.5.9, langchain-text-splitters 1.1.3, pypdf 7.0.0, python-multipart 0.0.33 on Python 3.13).

- [ ] **Step 2: Write the failing tests**

`apps/api/tests/documents/pdf.py`:

```python
def make_pdf(text: str) -> bytes:
    """A minimal one-page PDF with Helvetica text that pypdf can extract."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)
```

`apps/api/tests/documents/test_parsing.py`:

```python
import pytest
from documents.pdf import make_pdf  # tests/ is on pythonpath

from study_tutor.documents.parsing import extract_text, safe_filename
from study_tutor.errors import InvalidInputError


def test_extracts_pdf_text() -> None:
    assert extract_text("notes.PDF", make_pdf("Loops repeat a block of code")) == "Loops repeat a block of code"


def test_extracts_markdown_and_text() -> None:
    assert extract_text("notes.md", "# Loops\n\nThey repeat.".encode()) == "# Loops\n\nThey repeat."
    assert extract_text("notes.txt", b"  plain text  ") == "plain text"


@pytest.mark.parametrize(
    ("filename", "data", "message"),
    [
        ("notes.docx", b"PK...", "Unsupported file type"),
        ("notes.pdf", b"not a pdf", "could not be read"),
        ("notes.txt", "café".encode("latin-1"), "UTF-8"),
        ("notes.md", b"   \n\n ", "No readable text"),
    ],
)
def test_rejects_bad_files(filename: str, data: bytes, message: str) -> None:
    with pytest.raises(InvalidInputError, match=message):
        extract_text(filename, data)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("../../etc/passwd.txt", "passwd.txt"), ("C:\\Users\\a\\notes.md", "notes.md"), (None, "document"),
     ("", "document"), ("x" * 300 + ".md", "x" * 197 + ".md")],
)
def test_safe_filename(raw: str | None, expected: str) -> None:
    assert safe_filename(raw) == expected
```

`apps/api/tests/documents/test_chunking.py`:

```python
import pytest

from study_tutor.documents.chunking import CHUNK_SIZE, MAX_CHUNKS, split_text
from study_tutor.errors import InvalidInputError


def test_short_text_is_one_chunk() -> None:
    assert split_text("Loops repeat code.") == ["Loops repeat code."]


def test_long_text_is_split_with_bounded_chunks() -> None:
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 120 for i in range(10))
    chunks = split_text(text)
    assert len(chunks) > 1
    assert all(0 < len(chunk) <= CHUNK_SIZE for chunk in chunks)


def test_too_many_chunks_is_rejected() -> None:
    with pytest.raises(InvalidInputError, match="too long"):
        split_text("word " * (CHUNK_SIZE * MAX_CHUNKS // 4))
```

`apps/api/tests/db/test_documents.py`:

```python
from conftest import FixedClock, make_learner

from study_tutor.db.database import Database
from study_tutor.db.documents import DocumentRepo
from study_tutor.db.learners import LearnerRepo


async def test_documents_are_scoped_to_their_learner(db: Database, clock: FixedClock) -> None:
    ada = await make_learner(db, clock, "ada")
    bob = await make_learner(db, clock, "bob")
    repo = DocumentRepo(db, clock)

    first = await repo.create(ada.id, "D1", "notes.md", 120, 1)
    clock.advance(minutes=1)
    second = await repo.create(ada.id, "D2", "book.pdf", 9000, 7)

    assert await repo.list(ada.id) == [second, first]
    assert await repo.count(ada.id) == 2
    assert await repo.get(bob.id, "D1") is None
    await repo.delete(bob.id, "D1")
    assert await repo.get(ada.id, "D1") == first

    await repo.delete(ada.id, "D1")
    assert await repo.list(ada.id) == [second]


async def test_documents_are_deleted_with_the_learner(db: Database, clock: FixedClock) -> None:
    ada = await make_learner(db, clock)
    await DocumentRepo(db, clock).create(ada.id, "D1", "notes.md", 120, 1)

    await LearnerRepo(db, clock).delete(ada.id)

    assert await DocumentRepo(db, clock).count(ada.id) == 0
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/documents tests/db/test_documents.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'study_tutor.documents'`.

- [ ] **Step 4: Implement**

`apps/api/src/study_tutor/documents/parsing.py`:

```python
from io import BytesIO
from pathlib import PurePosixPath, PureWindowsPath

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from study_tutor.errors import InvalidInputError

SUPPORTED = (".pdf", ".md", ".txt")
MAX_FILENAME = 200


def safe_filename(name: str | None) -> str:
    base = PurePosixPath(PureWindowsPath(name or "").name).name.strip()
    if not base:
        return "document"
    if len(base) <= MAX_FILENAME:
        return base
    stem, dot, suffix = base.rpartition(".")
    if not dot:
        return base[:MAX_FILENAME]
    return stem[: MAX_FILENAME - len(suffix) - 1] + "." + suffix


def _pdf_text(data: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise InvalidInputError("Encrypted PDFs are not supported.")
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        raise InvalidInputError("This PDF could not be read.") from exc


def extract_text(filename: str, data: bytes) -> str:
    suffix = PurePosixPath(filename.lower()).suffix
    if suffix not in SUPPORTED:
        raise InvalidInputError("Unsupported file type. Upload a .pdf, .md or .txt file.")
    if suffix == ".pdf":
        text = _pdf_text(data)
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise InvalidInputError("Text files must be UTF-8 encoded.") from exc
    text = text.strip()
    if not text:
        raise InvalidInputError("No readable text found in this file.")
    return text
```

`apps/api/src/study_tutor/documents/chunking.py`:

```python
from langchain_text_splitters import RecursiveCharacterTextSplitter

from study_tutor.errors import InvalidInputError

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
MAX_CHUNKS = 300

_splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)


def split_text(text: str) -> list[str]:
    chunks = [chunk.strip() for chunk in _splitter.split_text(text) if chunk.strip()]
    if len(chunks) > MAX_CHUNKS:
        raise InvalidInputError("This document is too long. Split it into smaller files.")
    return chunks
```

Append to `SCHEMA` in `apps/api/src/study_tutor/db/schema.py`:

```sql
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    chunk_count INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_documents_learner ON documents (learner_id, created_at);
```

`apps/api/src/study_tutor/db/documents.py`:

```python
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
        record = DocumentRecord(document_id, learner_id, filename, size_bytes, chunk_count, to_iso(self._clock()))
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
            await conn.execute("DELETE FROM documents WHERE learner_id = ? AND id = ?", (learner_id, document_id))

    async def count(self, learner_id: str) -> int:
        async with self._db.transaction() as conn:
            cursor = await conn.execute("SELECT COUNT(*) FROM documents WHERE learner_id = ?", (learner_id,))
            row = await cursor.fetchone()
        return int(row[0]) if row else 0
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest -v && uv run mypy src`
Expected: PASS, and mypy reports no issues. If mypy flags `pypdf` or `langchain_text_splitters` as untyped, add `[[tool.mypy.overrides]] module = ["pypdf.*"] ignore_missing_imports = true` for that module only.

- [ ] **Step 6: Commit**

```bash
git add apps/api/pyproject.toml apps/api/uv.lock apps/api/src/study_tutor/documents apps/api/src/study_tutor/db apps/api/tests/documents apps/api/tests/db/test_documents.py
git commit -m "feat(api): document text extraction, chunking and storage records"
```

---

### Task 27: Per-learner ChromaDB material store

**Files:**
- Create: `apps/api/src/study_tutor/documents/store.py`
- Test: `apps/api/tests/documents/test_store.py`

**Interfaces:**
- Consumes: `SourceChunk` (Task 6), `LLMUnavailableError`, `langchain_core.embeddings.Embeddings`.
- Produces:
  - `MaterialStore` protocol: `async add(learner_id, document_id, filename, chunks: Sequence[str]) -> None`, `async search(learner_id, query: str, k: int) -> list[SourceChunk]`, `async delete_document(learner_id, document_id) -> None`, `async delete_learner(learner_id) -> None`.
  - `ChromaMaterialStore(path: str, embeddings: Embeddings, *, embedding_model: str = "embedding model")`.
  - `collection_name(learner_id: str) -> str` (`"learner-<id>"`).
- ChromaDB calls are synchronous and run in `asyncio.to_thread`. Embedding connection failures map to `LLMUnavailableError("The embedding model is unavailable. Check that Ollama is running and '<model>' is pulled.")`.

- [ ] **Step 1: Write the failing tests**

`apps/api/tests/documents/test_store.py`:

```python
from pathlib import Path

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding, Embeddings

from study_tutor.documents.store import ChromaMaterialStore
from study_tutor.errors import LLMUnavailableError


class OfflineEmbeddings(Embeddings):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise ConnectionError("refused")

    def embed_query(self, text: str) -> list[float]:
        raise ConnectionError("refused")


def store(tmp_path: Path) -> ChromaMaterialStore:
    return ChromaMaterialStore(str(tmp_path / "chroma"), DeterministicFakeEmbedding(size=32))


async def test_add_and_search(tmp_path: Path) -> None:
    materials = store(tmp_path)
    await materials.add("A", "D1", "notes.md", ["for loops iterate", "while loops check a condition"])

    found = await materials.search("A", "loops", k=5)

    assert len(found) == 2
    assert {(s.document_id, s.filename) for s in found} == {("D1", "notes.md")}
    assert {s.chunk_index for s in found} == {0, 1}
    assert {s.text for s in found} == {"for loops iterate", "while loops check a condition"}


async def test_learners_are_isolated(tmp_path: Path) -> None:
    materials = store(tmp_path)
    await materials.add("A", "D1", "notes.md", ["secret notes"])

    assert await materials.search("B", "notes", k=3) == []


async def test_delete_document_and_learner(tmp_path: Path) -> None:
    materials = store(tmp_path)
    await materials.add("A", "D1", "one.md", ["first"])
    await materials.add("A", "D2", "two.md", ["second"])

    await materials.delete_document("A", "D1")
    assert [s.document_id for s in await materials.search("A", "x", k=5)] == ["D2"]

    await materials.delete_learner("A")
    await materials.delete_learner("A")  # deleting twice is fine
    assert await materials.search("A", "x", k=5) == []


async def test_persists_across_instances(tmp_path: Path) -> None:
    await store(tmp_path).add("A", "D1", "notes.md", ["kept"])
    assert [s.text for s in await store(tmp_path).search("A", "kept", k=1)] == ["kept"]


async def test_embedding_outage_is_reported(tmp_path: Path) -> None:
    materials = ChromaMaterialStore(str(tmp_path / "chroma"), OfflineEmbeddings(), embedding_model="nomic-embed-text")

    with pytest.raises(LLMUnavailableError, match="nomic-embed-text"):
        await materials.add("A", "D1", "notes.md", ["text"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/documents/test_store.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

`apps/api/src/study_tutor/documents/store.py`:

```python
import asyncio
from collections.abc import Sequence
from typing import Any, Protocol

import chromadb
import httpx
from chromadb.config import Settings as ChromaSettings
from chromadb.errors import NotFoundError as ChromaNotFoundError
from langchain_core.embeddings import Embeddings
from ollama import ResponseError

from study_tutor.errors import LLMUnavailableError
from study_tutor.tutor.schemas import SourceChunk

_CONNECTION_ERRORS = (httpx.TransportError, ConnectionError, TimeoutError, ResponseError)


class MaterialStore(Protocol):
    async def add(self, learner_id: str, document_id: str, filename: str, chunks: Sequence[str]) -> None: ...

    async def search(self, learner_id: str, query: str, k: int) -> list[SourceChunk]: ...

    async def delete_document(self, learner_id: str, document_id: str) -> None: ...

    async def delete_learner(self, learner_id: str) -> None: ...


def collection_name(learner_id: str) -> str:
    return f"learner-{learner_id}"


def _as_int(value: object) -> int:
    return int(value) if isinstance(value, int | float | str) else 0


class ChromaMaterialStore:
    """One Chroma collection per learner. Chroma's client is synchronous, so calls run in a thread."""

    def __init__(self, path: str, embeddings: Embeddings, *, embedding_model: str = "embedding model") -> None:
        # chromadb's type hints are looser than mypy --strict expects, so the client stays `Any` here.
        self._client: Any = chromadb.PersistentClient(path=path, settings=ChromaSettings(anonymized_telemetry=False))
        self._embeddings = embeddings
        self._embedding_model = embedding_model

    def _unavailable(self) -> LLMUnavailableError:
        return LLMUnavailableError(
            "The embedding model is unavailable. Check that Ollama is running and "
            f"'{self._embedding_model}' is pulled."
        )

    def _collection(self, learner_id: str) -> Any:
        return self._client.get_or_create_collection(
            name=collection_name(learner_id), metadata={"hnsw:space": "cosine"}
        )

    async def add(self, learner_id: str, document_id: str, filename: str, chunks: Sequence[str]) -> None:
        try:
            vectors = await self._embeddings.aembed_documents(list(chunks))
        except _CONNECTION_ERRORS as exc:
            raise self._unavailable() from exc
        collection = await asyncio.to_thread(self._collection, learner_id)
        await asyncio.to_thread(
            collection.add,
            ids=[f"{document_id}:{index}" for index in range(len(chunks))],
            documents=list(chunks),
            metadatas=[
                {"document_id": document_id, "filename": filename, "chunk_index": index}
                for index in range(len(chunks))
            ],
            embeddings=vectors,
        )

    async def search(self, learner_id: str, query: str, k: int) -> list[SourceChunk]:
        collection = await asyncio.to_thread(self._collection, learner_id)
        available = int(await asyncio.to_thread(collection.count))
        if available == 0:
            return []
        try:
            vector = await self._embeddings.aembed_query(query)
        except _CONNECTION_ERRORS as exc:
            raise self._unavailable() from exc
        result = await asyncio.to_thread(collection.query, query_embeddings=[vector], n_results=min(k, available))
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        return [
            SourceChunk(
                document_id=str(meta.get("document_id", "")),
                filename=str(meta.get("filename", "")),
                chunk_index=_as_int(meta.get("chunk_index")),
                text=str(text),
            )
            for text, meta in zip(documents, metadatas, strict=True)
        ]

    async def delete_document(self, learner_id: str, document_id: str) -> None:
        collection = await asyncio.to_thread(self._collection, learner_id)
        await asyncio.to_thread(collection.delete, where={"document_id": document_id})

    async def delete_learner(self, learner_id: str) -> None:
        try:
            await asyncio.to_thread(self._client.delete_collection, collection_name(learner_id))
        except (ChromaNotFoundError, ValueError):
            pass
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest tests/documents -v && uv run mypy src`
Expected: PASS, and mypy reports no issues.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/study_tutor/documents/store.py apps/api/tests/documents/test_store.py
git commit -m "feat(api): per-learner ChromaDB material store"
```

---

### Task 28: Document API and grounded lessons

**Files:**
- Create: `apps/api/src/study_tutor/api/routes/documents.py`
- Modify: `apps/api/src/study_tutor/api/models.py` (`DocumentOut`)
- Modify: `apps/api/src/study_tutor/api/app_state.py` (`documents`, `materials`)
- Modify: `apps/api/src/study_tutor/api/app.py` (`materials` parameter, router)
- Modify: `apps/api/src/study_tutor/api/routes/account.py` (delete the learner's collection)
- Modify: `apps/api/src/study_tutor/tutor/nodes.py` (`TutorContext.materials`, `retrieve`)
- Modify: `apps/api/tests/conftest.py` (`app` fixture injects a fake-embedding store)
- Modify: `packages/api-types/*` (regenerate)
- Test: `apps/api/tests/api/test_documents.py`, `apps/api/tests/tutor/test_retrieve.py`

**Interfaces:**
- Consumes: Tasks 26–27, `TutorContext`, `Services`, `track`.
- Produces:
  - `TutorContext.materials: MaterialStore | None = None` (a new last field with a default, so existing constructors keep working), `nodes.SOURCES_PER_TOPIC = 3`.
  - `create_app(settings=None, *, model=None, clock=utc_now, materials: MaterialStore | None = None)`. The default store is `ChromaMaterialStore(settings.chroma_path, OllamaEmbeddings(model=settings.embedding_model, base_url=settings.ollama_base_url), embedding_model=settings.embedding_model)`.
  - `Services.documents: DocumentRepo`, `Services.materials: MaterialStore`.
  - `DocumentOut(id, filename, size_bytes, chunk_count, created_at)`.
  - Routes: `POST /api/documents` (multipart field `file`, 201, `uploadDocument`), `GET /api/documents` (`listDocuments`), `DELETE /api/documents/{document_id}` (204, `deleteDocument`).

- [ ] **Step 1: Write the failing tests**

In `apps/api/tests/conftest.py`, replace the `app` fixture (merge the imports below into the file's top import section):

```python
from langchain_core.embeddings import DeterministicFakeEmbedding

from study_tutor.documents.store import ChromaMaterialStore


@pytest.fixture
def materials(settings: Settings) -> ChromaMaterialStore:
    return ChromaMaterialStore(settings.chroma_path, DeterministicFakeEmbedding(size=32))


@pytest.fixture
def app(settings: Settings, fake_model: FakeTutorModel, clock: FixedClock, materials: ChromaMaterialStore) -> FastAPI:
    return create_app(settings, model=fake_model, clock=clock, materials=materials)
```

In `tests/api/test_restart.py`, pass `materials=ChromaMaterialStore(settings.chroma_path, DeterministicFakeEmbedding(size=32))` to both `create_app` calls, so the test never builds a real Ollama embeddings client.

`apps/api/tests/tutor/test_retrieve.py`:

```python
import dataclasses
from pathlib import Path
from typing import Any

from conftest import TutorHarness
from langchain_core.embeddings import DeterministicFakeEmbedding

from study_tutor.documents.store import ChromaMaterialStore
from study_tutor.tutor.graph import RECURSION_LIMIT


async def test_retrieve_grounds_the_lesson(harness: TutorHarness, tmp_path: Path) -> None:
    materials = ChromaMaterialStore(str(tmp_path / "chroma"), DeterministicFakeEmbedding(size=32))
    await materials.add(harness.learner_id, "D1", "notes.md", ["Variables name values."])
    harness.context = dataclasses.replace(harness.context, materials=materials)
    session = await harness.sessions.create(harness.learner_id)
    config: Any = {"configurable": {"thread_id": session.id}, "recursion_limit": RECURSION_LIMIT}

    events = [
        part["data"]
        async for part in harness.graph.astream(
            {"learner_id": harness.learner_id, "session_id": session.id, "topics_done": []},
            config, context=harness.context, stream_mode=["custom"], version="v2",
        )
    ]

    assert events[0]["sources"] == [{"document_id": "D1", "filename": "notes.md", "chunk_index": 0}]
    request = harness.model.lesson_requests[-1]
    assert [s.text for s in request.sources] == ["Variables name values."]
    assert [s.text for s in harness.model.quiz_requests[-1].sources] == ["Variables name values."]


async def test_retrieve_without_store_has_no_sources(harness: TutorHarness) -> None:
    session = await harness.sessions.create(harness.learner_id)
    config: Any = {"configurable": {"thread_id": session.id}}
    await harness.graph.ainvoke(
        {"learner_id": harness.learner_id, "session_id": session.id, "topics_done": []},
        config, context=harness.context,
    )
    assert harness.model.lesson_requests[-1].sources == []
```

`apps/api/tests/api/test_documents.py`:

```python
import asyncio

from conftest import PASSWORD, create_profile, signup
from fastapi.testclient import TestClient
from sse import parse_sse

from study_tutor.documents.store import ChromaMaterialStore
from study_tutor.llm.fake import FakeTutorModel


def upload(client: TestClient, name: str, data: bytes, content_type: str = "text/markdown") -> dict[str, object]:
    response = client.post("/api/documents", files={"file": (name, data, content_type)})
    assert response.status_code == 201, response.text
    return dict(response.json())


def test_upload_list_and_delete(client: TestClient) -> None:
    signup(client)
    created = upload(client, "notes.md", b"# Variables\n\nA variable names a value.")

    assert created["filename"] == "notes.md" and created["chunk_count"] == 1
    assert client.get("/api/documents").json() == [created]

    assert client.delete(f"/api/documents/{created['id']}").status_code == 204
    assert client.get("/api/documents").json() == []


def test_uploads_ground_new_lessons(client: TestClient, fake_model: FakeTutorModel) -> None:
    signup(client)
    create_profile(client)
    upload(client, "notes.md", b"A variable names a value.")
    session_id = client.post("/api/sessions").json()["session_id"]

    events = parse_sse(client.post(f"/api/sessions/{session_id}/advance", json={"kind": "start"}).text)

    assert events[0]["sources"][0]["filename"] == "notes.md"
    assert fake_model.lesson_requests[-1].sources[0].text == "A variable names a value."


def test_rejects_bad_uploads(client: TestClient) -> None:
    signup(client)
    unsupported = client.post("/api/documents", files={"file": ("a.docx", b"PK", "application/octet-stream")})
    empty = client.post("/api/documents", files={"file": ("a.md", b"   ", "text/markdown")})
    too_big = client.post("/api/documents", files={"file": ("a.txt", b"x" * (5 * 1024 * 1024 + 1), "text/plain")})

    assert [r.status_code for r in (unsupported, empty, too_big)] == [422, 422, 422]
    assert "5 MB" in too_big.json()["detail"]
    assert client.get("/api/documents").json() == []


def test_documents_are_private(client: TestClient) -> None:
    signup(client, "ada")
    doc = upload(client, "ada.md", b"Ada's private notes.")

    signup(client, "bob")
    assert client.get("/api/documents").json() == []
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 404


def test_account_deletion_removes_material(client: TestClient, materials: ChromaMaterialStore) -> None:
    learner = signup(client)
    upload(client, "notes.md", b"Some notes.")

    client.request("DELETE", "/api/account", json={"password": PASSWORD})

    assert asyncio.run(materials.search(str(learner["id"]), "notes", k=3)) == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/tutor/test_retrieve.py tests/api/test_documents.py -v`
Expected: FAIL. `create_app()` does not accept `materials`, and `TutorContext` has no `materials` field.

- [ ] **Step 3: Implement**

In `apps/api/src/study_tutor/tutor/nodes.py`, add the import `from study_tutor.documents.store import MaterialStore`, then add the field and constant:

```python
SOURCES_PER_TOPIC = 3


@dataclass(frozen=True)
class TutorContext:
    model: TutorModel
    profiles: ProfileRepo
    progress: ProgressRepo
    sessions: SessionRepo
    clock: Clock
    max_topics_per_session: int
    materials: MaterialStore | None = None
```

Replace `retrieve`:

```python
async def retrieve(state: TutorState, runtime: Runtime[TutorContext]) -> TutorState:
    ctx = runtime.context
    if ctx.materials is None:
        return {"sources": []}
    topic = TopicContext.model_validate(state["topic"])
    sources = await ctx.materials.search(
        state["learner_id"], f"{topic.title}. {topic.summary}", k=SOURCES_PER_TOPIC
    )
    return {"sources": [source.model_dump(mode="json") for source in sources]}
```

Append to `apps/api/src/study_tutor/api/models.py`:

```python
from study_tutor.db.documents import DocumentRecord


class DocumentOut(OutputModel):
    id: str
    filename: str
    size_bytes: int
    chunk_count: int
    created_at: str

    @classmethod
    def from_record(cls, record: DocumentRecord) -> Self:
        return cls(
            id=record.id,
            filename=record.filename,
            size_bytes=record.size_bytes,
            chunk_count=record.chunk_count,
            created_at=record.created_at,
        )
```

(Move the import to the top of the file.)

In `apps/api/src/study_tutor/api/app_state.py`, add these fields after `sessions` (import `DocumentRepo` and `MaterialStore`):

```python
    documents: DocumentRepo
    materials: MaterialStore
```

`apps/api/src/study_tutor/api/routes/documents.py`:

```python
from uuid import uuid4

from fastapi import APIRouter, UploadFile
from starlette.concurrency import run_in_threadpool

from study_tutor.api.deps import CurrentLearner, ServicesDep
from study_tutor.api.models import DocumentOut
from study_tutor.documents.chunking import split_text
from study_tutor.documents.parsing import extract_text, safe_filename
from study_tutor.errors import InvalidInputError, NotFoundError
from study_tutor.metrics import track

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("", status_code=201, response_model=DocumentOut, operation_id="uploadDocument")
async def upload_document(file: UploadFile, learner: CurrentLearner, services: ServicesDep) -> DocumentOut:
    limit_mb = services.settings.max_upload_mb
    data = await file.read(limit_mb * 1024 * 1024 + 1)
    if len(data) > limit_mb * 1024 * 1024:
        raise InvalidInputError(f"Files must be {limit_mb} MB or smaller.")
    filename = safe_filename(file.filename)
    text = await run_in_threadpool(extract_text, filename, data)
    chunks = split_text(text)
    document_id = uuid4().hex
    async with track("upload_document", learner_id=learner.id, document_id=document_id):
        await services.materials.add(learner.id, document_id, filename, chunks)
    try:
        record = await services.documents.create(learner.id, document_id, filename, len(data), len(chunks))
    except Exception:
        await services.materials.delete_document(learner.id, document_id)
        raise
    return DocumentOut.from_record(record)


@router.get("", response_model=list[DocumentOut], operation_id="listDocuments")
async def list_documents(learner: CurrentLearner, services: ServicesDep) -> list[DocumentOut]:
    return [DocumentOut.from_record(record) for record in await services.documents.list(learner.id)]


@router.delete("/{document_id}", status_code=204, operation_id="deleteDocument")
async def delete_document(document_id: str, learner: CurrentLearner, services: ServicesDep) -> None:
    if await services.documents.get(learner.id, document_id) is None:
        raise NotFoundError("Document not found.")
    await services.materials.delete_document(learner.id, document_id)
    await services.documents.delete(learner.id, document_id)
```

In `apps/api/src/study_tutor/api/app.py`:
- Add the parameter `materials: MaterialStore | None = None` to `create_app`.
- Inside the lifespan, build:

```python
            material_store = materials or ChromaMaterialStore(
                settings.chroma_path,
                OllamaEmbeddings(model=settings.embedding_model, base_url=settings.ollama_base_url),
                embedding_model=settings.embedding_model,
            )
```

- Pass `materials=material_store` to `TutorContext(...)`, and `documents=DocumentRepo(db, clock), materials=material_store` to `Services(...)`.
- Import `OllamaEmbeddings` from `langchain_ollama`, plus `ChromaMaterialStore`, `MaterialStore` and `DocumentRepo`.
- Set `ROUTERS = [health.router, auth.router, profile.router, progress.router, sessions.router, account.router, documents.router]`.

In `apps/api/src/study_tutor/api/routes/account.py`, call `await services.materials.delete_learner(learner.id)` right after `delete_threads`.

- [ ] **Step 4: Regenerate API types and run everything**

Run: `make api-types && cd apps/api && uv run pytest -v && uv run mypy src && cd ../.. && pnpm typecheck`
Expected: all tests PASS (including the drift test after regeneration), mypy is clean, and tsc is clean.

- [ ] **Step 5: Commit**

```bash
git add apps/api packages/api-types
git commit -m "feat(api): document upload API and retrieval-grounded lessons"
```

---

### Task 29: Study material page (upload, list, delete)

**Files:**
- Modify: `apps/web/src/api/client.ts` (`listDocuments`, `uploadDocument`, `deleteDocument`), `apps/web/src/api/types.ts` (`DocumentOut`)
- Create: `apps/web/src/features/documents/DocumentsPage.tsx`
- Modify: `apps/web/src/app/routes.tsx` (`/documents`), `apps/web/src/app/Layout.tsx` (nav link), `apps/web/src/app/queryKeys.ts` (`documents`)
- Test: `apps/web/src/features/documents/DocumentsPage.test.tsx`

**Interfaces:**
- Consumes: Task 28 endpoints, UI kit, `ConfirmDialog`, `formatDate`.
- Produces: `DocumentsPage`, `api.listDocuments(): Promise<DocumentOut[]>`, `api.uploadDocument(file: File): Promise<DocumentOut>`, `api.deleteDocument(id: string): Promise<void>`, `queryKeys.documents`, and a "Study material" nav link.

- [ ] **Step 1: Write the failing tests**

`apps/web/src/features/documents/DocumentsPage.test.tsx`:

```tsx
import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import type { DocumentOut } from '../../api/types.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'

const notes: DocumentOut = {
  id: 'D1', filename: 'notes.md', size_bytes: 2048, chunk_count: 3, created_at: '2026-11-06T12:00:00+00:00',
}

test('lists, uploads and deletes study material', async () => {
  let documents: DocumentOut[] = [notes]
  server.use(
    http.get('/api/documents', () => HttpResponse.json(documents)),
    http.post('/api/documents', ({ request }) => {
      // Node's fetch cannot serialise jsdom's FormData/File, so the body is not parsed here; real
      // browsers send the file normally. The test checks that a multipart request was made.
      expect(request.headers.get('content-type')).toMatch(/^multipart\/form-data/)
      const created = { ...notes, id: 'D2', filename: 'loops.md' }
      documents = [created, ...documents]
      return HttpResponse.json(created, { status: 201 })
    }),
    http.delete('/api/documents/D1', () => {
      documents = documents.filter((d) => d.id !== 'D1')
      return new HttpResponse(null, { status: 204 })
    }),
  )
  const { user } = renderApp('/documents')

  const list = await screen.findByRole('list', { name: 'Your documents' })
  expect(within(list).getByText('notes.md')).toBeInTheDocument()
  expect(within(list).getByText('2 KB · 3 sections · added Nov 6, 2026')).toBeInTheDocument()

  await user.upload(screen.getByLabelText('Choose a file'), new File(['# Loops'], 'loops.md', { type: 'text/markdown' }))
  await user.click(screen.getByRole('button', { name: 'Upload' }))
  expect(await within(list).findByText('loops.md')).toBeInTheDocument()

  await user.click(within(list).getByRole('button', { name: 'Delete notes.md' }))
  await user.click(screen.getByRole('button', { name: 'Yes, delete' }))
  await expect.poll(() => within(list).queryByText('notes.md')).toBeNull()
})

test('shows upload errors from the API', async () => {
  server.use(
    http.get('/api/documents', () => HttpResponse.json([])),
    http.post('/api/documents', () => HttpResponse.json(
      { detail: 'Unsupported file type. Upload a .pdf, .md or .txt file.', code: 'invalid_input' }, { status: 422 },
    )),
  )
  const { user } = renderApp('/documents')

  expect(await screen.findByText(/No study material yet/)).toBeInTheDocument()
  await user.upload(screen.getByLabelText('Choose a file'), new File(['x'], 'notes.txt', { type: 'text/plain' }))
  await user.click(screen.getByRole('button', { name: 'Upload' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('Unsupported file type')
})
```

`user.upload` respects the input's `accept` attribute. The test files use `.md` and `.txt`, which are accepted.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pnpm --filter @study-tutor/web test -- src/features/documents`
Expected: FAIL. The module cannot be resolved.

- [ ] **Step 3: Implement**

Add to `src/api/types.ts`:

```ts
export type DocumentOut = Schemas['DocumentOut']
```

Add to the `api` object in `src/api/client.ts` (import `DocumentOut`):

```ts
  listDocuments: () => apiFetch<DocumentOut[]>('/api/documents'),
  uploadDocument: (file: File) => {
    const body = new FormData()
    body.append('file', file)
    return apiFetch<DocumentOut>('/api/documents', { method: 'POST', body })
  },
  deleteDocument: (documentId: string) =>
    apiFetch<void>(`/api/documents/${encodeURIComponent(documentId)}`, { method: 'DELETE' }),
```

Add `documents: ['documents'] as const,` to `queryKeys`.

`src/features/documents/DocumentsPage.tsx`:

```tsx
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { api } from '../../api/client.ts'
import type { DocumentOut } from '../../api/types.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog.tsx'
import { formatDate } from '../../lib/format.ts'

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function DocumentsPage() {
  const queryClient = useQueryClient()
  const fileInput = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [pendingDelete, setPendingDelete] = useState<DocumentOut | null>(null)
  const documents = useQuery({ queryKey: queryKeys.documents, queryFn: api.listDocuments })
  const refresh = () => queryClient.invalidateQueries({ queryKey: queryKeys.documents })

  const upload = useMutation({
    mutationFn: (selected: File) => api.uploadDocument(selected),
    onSuccess: async () => {
      setFile(null)
      if (fileInput.current) fileInput.current.value = ''
      await refresh()
    },
  })
  const remove = useMutation({
    mutationFn: (documentId: string) => api.deleteDocument(documentId),
    onSuccess: async () => {
      setPendingDelete(null)
      await refresh()
    },
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (file) upload.mutate(file)
  }

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-2xl font-semibold">Study material</h1>
        <p className="mt-1 text-slate-600">
          Upload notes or readings. New lessons and quizzes will draw on them and cite the parts they used.
        </p>
      </div>

      <form onSubmit={onSubmit} className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-5">
        <label htmlFor="document-file" className="text-sm font-medium">Choose a file</label>
        <input
          id="document-file"
          ref={fileInput}
          type="file"
          accept=".pdf,.md,.txt"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className="text-sm"
        />
        <p className="text-xs text-slate-500">PDF, Markdown or plain text, up to 5 MB.</p>
        {upload.isError && <Alert tone="error">{upload.error.message}</Alert>}
        <div>
          <Button type="submit" disabled={!file} loading={upload.isPending}>Upload</Button>
        </div>
      </form>

      <section aria-labelledby="documents-heading" className="flex flex-col gap-3">
        <h2 id="documents-heading" className="text-lg font-semibold">Your documents</h2>
        {documents.isPending && <p className="text-slate-600">Loading…</p>}
        {documents.isError && <Alert tone="error">{documents.error.message}</Alert>}
        {documents.data?.length === 0 && <p className="text-slate-600">No study material yet.</p>}
        {documents.data && documents.data.length > 0 && (
          <ul aria-label="Your documents" className="flex flex-col gap-2">
            {documents.data.map((doc) => (
              <li key={doc.id} className="flex items-center justify-between gap-4 rounded-md border border-slate-200 bg-white p-4">
                <div>
                  <p className="font-medium">{doc.filename}</p>
                  <p className="text-xs text-slate-500">
                    {`${formatSize(doc.size_bytes)} · ${doc.chunk_count} sections · added ${formatDate(doc.created_at)}`}
                  </p>
                </div>
                <Button variant="secondary" aria-label={`Delete ${doc.filename}`} onClick={() => setPendingDelete(doc)}>
                  Delete
                </Button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <ConfirmDialog
        open={pendingDelete !== null}
        title={`Delete ${pendingDelete?.filename ?? 'document'}?`}
        confirmLabel="Yes, delete"
        pending={remove.isPending}
        onConfirm={() => pendingDelete && remove.mutate(pendingDelete.id)}
        onCancel={() => setPendingDelete(null)}
      >
        <p>Future lessons will no longer use this document.</p>
        {remove.isError && <Alert tone="error">{remove.error.message}</Alert>}
      </ConfirmDialog>
    </div>
  )
}
```

In `Layout.tsx`, add `<NavLink to="/documents" className={navClass}>Study material</NavLink>` between Dashboard and Settings. In `routes.tsx`, add `{ path: '/documents', element: <DocumentsPage /> }` to the protected pages.

- [ ] **Step 4: Run tests to verify they pass**

Run: `make lint typecheck test`
Expected: PASS.

- [ ] **Step 5: Manual check (real Ollama)**

Run `ollama pull nomic-embed-text`, then `make dev`. Upload a Markdown file about the course subject and start a session. The lesson ends with a "Sources" list naming the file.

- [ ] **Step 6: Commit**

```bash
git add apps/web/src
git commit -m "feat(web): study material upload and management"
```
