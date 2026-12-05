"""Upload checks: safe filename, size limit and content sniffing.

The client controls the filename and the Content-Type header, so neither is trusted.
The real file type is decided from the bytes, and it must agree with the extension.
"""

import io
import os
import re
import unicodedata
import zipfile
from typing import BinaryIO

from contextgate.core.errors import FileTooLargeError, InvalidFileError, UnsupportedFileTypeError

CHUNK_SIZE = 64 * 1024
MAX_FILENAME_LENGTH = 150
MAX_EXTENSION_LENGTH = 10

# A DOCX file is a zip archive. These limits protect against "zip bombs".
MAX_ZIP_ENTRIES = 2000
MAX_ZIP_UNCOMPRESSED_BYTES = 200 * 1024 * 1024

# extension -> (type found by looking at the bytes, content type we store)
ALLOWED_TYPES = {
    ".pdf": ("pdf", "application/pdf"),
    ".docx": (
        "docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ".txt": ("text", "text/plain"),
    ".md": ("text", "text/markdown"),
}

# Anything that is not a letter, digit, underscore, dot, dash or space becomes "_".
_UNSAFE_CHARS = re.compile(r"[^\w.\- ]")


def read_limited(stream: BinaryIO, max_bytes: int) -> bytes:
    """Read the whole upload, but stop as soon as it goes over the size limit."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = stream.read(CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise FileTooLargeError(
                f"The file is larger than the {max_bytes // (1024 * 1024)} MB limit."
            )
        chunks.append(chunk)
    return b"".join(chunks)


def sanitize_filename(raw_name: str | None) -> str:
    """Return a safe display name. It is never used to build a path on disk."""
    name = unicodedata.normalize("NFKC", raw_name or "")
    # Keep only the last part, so "../../etc/passwd.txt" becomes "passwd.txt".
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = _UNSAFE_CHARS.sub("_", name).strip(" .")

    stem, extension = os.path.splitext(name)
    if not stem:
        raise InvalidFileError("The file needs a valid name.")
    if len(extension) > MAX_EXTENSION_LENGTH:
        raise UnsupportedFileTypeError("Allowed file types: PDF, DOCX, TXT and MD.")
    stem = stem[: MAX_FILENAME_LENGTH - len(extension)]
    return stem + extension.lower()


def _looks_like_pdf(data: bytes) -> bool:
    return data.startswith(b"%PDF-")


def _looks_like_docx(data: bytes) -> bool:
    if not data.startswith(b"PK\x03\x04"):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ZIP_ENTRIES:
                return False
            if sum(entry.file_size for entry in entries) > MAX_ZIP_UNCOMPRESSED_BYTES:
                return False
            names = {entry.filename for entry in entries}
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, ValueError, OSError):
        return False
    return "[Content_Types].xml" in names and "word/document.xml" in names


def _looks_like_text(data: bytes) -> bool:
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def detect_kind(data: bytes) -> str | None:
    """Look at the bytes and say what the file really is."""
    if _looks_like_pdf(data):
        return "pdf"
    if _looks_like_docx(data):
        return "docx"
    if _looks_like_text(data):
        return "text"
    return None


def validate_content(safe_name: str, data: bytes) -> str:
    """Check the extension and the bytes agree. Returns the content type to store."""
    extension = os.path.splitext(safe_name)[1]
    allowed = ALLOWED_TYPES.get(extension)
    if allowed is None:
        raise UnsupportedFileTypeError("Allowed file types: PDF, DOCX, TXT and MD.")
    expected_kind, content_type = allowed
    if detect_kind(data) != expected_kind:
        raise UnsupportedFileTypeError("The file content does not match its extension.")
    return content_type