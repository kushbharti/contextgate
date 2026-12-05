"""Turn plain corpus text into the bytes of a PDF, DOCX, Markdown or text file."""

import io

from docx import Document
from fpdf import FPDF

PAGE_BREAK = "\n---page---\n"


def make_text_file(text: str) -> bytes:
    return text.encode("utf-8")


def make_docx_file(text: str) -> bytes:
    """One Word paragraph per block. Lines starting with # or ## become headings."""
    document = Document()
    for block in text.split("\n\n"):
        block = block.strip()
        if block.startswith("## "):
            document.add_heading(block[3:], level=2)
        elif block.startswith("# "):
            document.add_heading(block[2:], level=1)
        else:
            document.add_paragraph(block)

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_pdf_file(text: str) -> bytes:
    """One PDF page for each part of the text, split at the ---page--- marker."""
    pdf = FPDF()
    for page_text in text.split(PAGE_BREAK):
        pdf.add_page()
        pdf.set_font("Helvetica", size=12)

        lines = []
        for line in page_text.strip().split("\n"):
            line = line.removeprefix("## ").removeprefix("# ")  # PDFs get plain headings
            lines.append(line)
        pdf.multi_cell(0, 7, "\n".join(lines))

    return bytes(pdf.output())


def build_file(doc_format: str, text: str) -> bytes:
    if doc_format == "pdf":
        return make_pdf_file(text)
    if doc_format == "docx":
        return make_docx_file(text)
    if doc_format in ("md", "txt"):
        return make_text_file(text)
    raise ValueError(f"Unknown format: {doc_format}")