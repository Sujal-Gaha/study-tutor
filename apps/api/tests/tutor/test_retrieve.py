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
            config,
            context=harness.context,
            stream_mode=["custom"],
            version="v2",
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
        config,
        context=harness.context,
    )
    assert harness.model.lesson_requests[-1].sources == []
