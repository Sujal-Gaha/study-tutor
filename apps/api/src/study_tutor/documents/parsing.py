from io import BytesIO
from pathlib import PurePosixPath, PureWindowsPath

from pypdf import PdfReader

from study_tutor.errors import InvalidInputError

SUPPORTED = (".pdf", ".md", ".txt")
MAX_FILENAME = 200


def safe_filename(name: str | None) -> str:
    base = PurePosixPath(PureWindowsPath(name or "").name).name.strip()
    if base in ("", ".", ".."):
        return "document"
    if len(base) <= MAX_FILENAME:
        return base
    stem, dot, suffix = base.rpartition(".")
    keep = MAX_FILENAME - len(suffix) - 1
    if not dot or keep < 1:
        return base[:MAX_FILENAME]
    return stem[:keep] + "." + suffix


def _pdf_text(data: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise InvalidInputError("Encrypted PDFs are not supported.")
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    except InvalidInputError:
        raise
    except Exception as exc:  # untrusted input: pypdf raises many unrelated exception types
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
