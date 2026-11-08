import pytest
from documents.pdf import make_pdf  # tests/ is on pythonpath

from study_tutor.documents.parsing import extract_text, safe_filename
from study_tutor.errors import InvalidInputError


def test_extracts_pdf_text() -> None:
    assert (
        extract_text("notes.PDF", make_pdf("Loops repeat a block of code")) == "Loops repeat a block of code"
    )


def test_extracts_markdown_and_text() -> None:
    assert extract_text("notes.md", b"# Loops\n\nThey repeat.") == "# Loops\n\nThey repeat."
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
    [
        ("../../etc/passwd.txt", "passwd.txt"),
        ("C:\\Users\\a\\notes.md", "notes.md"),
        (None, "document"),
        ("", "document"),
        ("x" * 300 + ".md", "x" * 197 + ".md"),
    ],
)
def test_safe_filename(raw: str | None, expected: str) -> None:
    assert safe_filename(raw) == expected
