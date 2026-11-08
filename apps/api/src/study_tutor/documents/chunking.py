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
