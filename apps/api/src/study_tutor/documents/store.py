import asyncio
import contextlib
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

    def __init__(
        self,
        path: str,
        embeddings: Embeddings,
        *,
        embedding_model: str = "embedding model",
        max_distance: float | None = None,
    ) -> None:
        # chromadb's type hints are looser than mypy --strict expects, so the client stays `Any` here.
        self._client: Any = chromadb.PersistentClient(
            path=path, settings=ChromaSettings(anonymized_telemetry=False)
        )
        self._embeddings = embeddings
        self._embedding_model = embedding_model
        # Cosine distance (1 - similarity, 0..2). Nearest-neighbour search always returns k rows, so without
        # a cutoff unrelated material is handed to the lesson as if it were a source.
        self._max_distance = max_distance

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
        result = await asyncio.to_thread(
            collection.query,
            query_embeddings=[vector],
            n_results=min(k, available),
            include=["documents", "metadatas", "distances"],
        )
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        return [
            SourceChunk(
                document_id=str(meta.get("document_id", "")),
                filename=str(meta.get("filename", "")),
                chunk_index=_as_int(meta.get("chunk_index")),
                text=str(text),
            )
            for text, meta, distance in zip(documents, metadatas, distances, strict=True)
            if self._max_distance is None or distance <= self._max_distance
        ]

    async def delete_document(self, learner_id: str, document_id: str) -> None:
        collection = await asyncio.to_thread(self._collection, learner_id)
        await asyncio.to_thread(collection.delete, where={"document_id": document_id})

    async def delete_learner(self, learner_id: str) -> None:
        with contextlib.suppress(ChromaNotFoundError, ValueError):
            await asyncio.to_thread(self._client.delete_collection, collection_name(learner_id))
