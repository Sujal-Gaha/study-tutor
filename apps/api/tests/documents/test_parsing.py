import pytest
from documents.pdf import make_pdf  # tests/ is on pythonpath
from pypdf.errors import LimitReachedError

from study_tutor.documents import parsing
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


@pytest.mark.parametrize(
    "failure", [LimitReachedError("loop"), AttributeError("no setter"), RuntimeError("boom")]
)
def test_any_pdf_parser_failure_is_an_invalid_input(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    def broken_reader(_stream: object) -> None:
        raise failure

    monkeypatch.setattr(parsing, "PdfReader", broken_reader)

    with pytest.raises(InvalidInputError, match="could not be read"):
        extract_text("notes.pdf", make_pdf("Loops"))


def test_encrypted_pdf_is_rejected_with_its_own_message(monkeypatch: pytest.MonkeyPatch) -> None:
    class EncryptedReader:
        is_encrypted = True

        def __init__(self, _stream: object) -> None:
            pass

    monkeypatch.setattr(parsing, "PdfReader", EncryptedReader)

    with pytest.raises(InvalidInputError, match="Encrypted PDFs are not supported."):
        extract_text("notes.pdf", make_pdf("Loops"))


def test_safe_filename_never_exceeds_the_limit_and_rejects_dot_names() -> None:
    assert len(safe_filename("x.tar." + "z" * 250)) <= 200
    assert safe_filename("..") == "document"
    assert safe_filename(".") == "document"
