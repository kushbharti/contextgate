"""Turn stored files into plain text, page by page.

Page numbers are real for PDFs. DOCX, TXT and MD have no fixed pages, so they are
returned as one page. The parsers only read bytes: they never run macros or scripts.
"""

import io
import re
from dataclasses import dataclass

from docx import Document as load_docx
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

from contextgate.ingestion.validation import ALLOWED_TYPES

MAX_PAGES = 1000
MAX_CHARS = 5_000_000

PDF_TYPE = ALLOWED_TYPES[".pdf"][1]
DOCX_TYPE = ALLOWED_TYPES[".docx"][1]


class ParsingError(Exception):
    """An expected parsing failure. The message is short and safe to store and show."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class ParsedPage:
    number: int
    text: str


@dataclass(frozen=True)
class ParsedDocument:
    pages: list[ParsedPage]

    @property
    def char_count(self) -> int:
        return sum(len(page.text) for page in self.pages)


_TRAILING_SPACES = re.compile(r"[ \t]+\n")
_BLANK_LINES = re.compile(r"\n{3,}")
_HEADING_STYLE = re.compile(r"Heading (\d)")


def _clean(text: str) -> str:
    """Remove NUL characters, unify line endings and squeeze extra blank lines."""
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = _TRAILING_SPACES.sub("\n", text)
    return _BLANK_LINES.sub("\n\n", text).strip()


def _require_text(pages: list[ParsedPage]) -> ParsedDocument:
    if not pages:
        raise ParsingError("No readable text was found. Scanned documents are not supported yet.")
    return ParsedDocument(pages=pages)


def parse_pdf(data: bytes) -> ParsedDocument:
    pages: list[ParsedPage] = []
    total = 0
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ParsingError("The PDF is password protected.")
        if len(reader.pages) > MAX_PAGES:
            raise ParsingError(f"The PDF has more than {MAX_PAGES} pages.")
        for number, page in enumerate(reader.pages, start=1):
            text = _clean(page.extract_text() or "")
            total += len(text)
            if total > MAX_CHARS:
                raise ParsingError("The document contains too much text.")
            if text:
                pages.append(ParsedPage(number=number, text=text))
    except ParsingError:
        raise
    except Exception as exc:  # pypdf can raise many error types on broken files
        raise ParsingError("The PDF could not be read.") from exc
    return _require_text(pages)


def _heading_prefix(paragraph: Paragraph) -> str:
    """Return '#', '##' ... for heading paragraphs so the structure survives."""
    try:
        style = paragraph.style.name if paragraph.style is not None else ""
    except Exception:
        return ""
    if style == "Title":
        return "# "
    match = _HEADING_STYLE.fullmatch(style)
    if match:
        return "#" * min(int(match.group(1)), 6) + " "
    return ""


def parse_docx(data: bytes) -> ParsedDocument:
    blocks: list[str] = []
    try:
        document = load_docx(io.BytesIO(data))
        for child in document.element.body.iterchildren():
            if child.tag == qn("w:p"):
                paragraph = Paragraph(child, document)
                text = paragraph.text.strip()
                if text:
                    blocks.append(_heading_prefix(paragraph) + text)
            elif child.tag == qn("w:tbl"):
                table = Table(child, document)
                rows = []
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    if any(cells):
                        rows.append(" | ".join(cells))
                if rows:
                    blocks.append("\n".join(rows))
    except Exception as exc:
        raise ParsingError("The DOCX file could not be read.") from exc

    text = _clean("\n\n".join(blocks))
    if len(text) > MAX_CHARS:
        raise ParsingError("The document contains too much text.")
    return _require_text([ParsedPage(number=1, text=text)] if text else [])


def parse_text(data: bytes) -> ParsedDocument:
    try:
        text = _clean(data.decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise ParsingError("The text file is not valid UTF-8.") from exc
    if len(text) > MAX_CHARS:
        raise ParsingError("The document contains too much text.")
    return _require_text([ParsedPage(number=1, text=text)] if text else [])


_PARSERS = {
    PDF_TYPE: parse_pdf,
    DOCX_TYPE: parse_docx,
    "text/plain": parse_text,
    "text/markdown": parse_text,
}


def parse_document(content_type: str, data: bytes) -> ParsedDocument:
    parser = _PARSERS.get(content_type)
    if parser is None:
        raise ParsingError("This file type cannot be parsed.")
    return parser(data)