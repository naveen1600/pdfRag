"""1) PDF parsing — extract text per page."""

from __future__ import annotations

import io

from pypdf import PdfReader


def parse_pdf(data: bytes) -> list[tuple[int, str]]:
    """Extract text from a PDF, returned as (page_number, page_text) pairs.

    Page numbers are 1-indexed so they line up with what a human sees.
    """
    reader = PdfReader(io.BytesIO(data))
    pages: list[tuple[int, str]] = []
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            pages.append((i, text))
    return pages
