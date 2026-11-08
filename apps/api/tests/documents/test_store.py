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
    materials = ChromaMaterialStore(
        str(tmp_path / "chroma"), OfflineEmbeddings(), embedding_model="nomic-embed-text"
    )

    with pytest.raises(LLMUnavailableError, match="nomic-embed-text"):
        await materials.add("A", "D1", "notes.md", ["text"])
