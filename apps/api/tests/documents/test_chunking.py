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
