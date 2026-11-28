"""2) Chunking — split page text into overlapping word windows."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Chunk:
    text: str
    page: int
    index: int


def chunk_pages(
    pages: list[tuple[int, str]],
    chunk_words: int = 220,
    overlap_words: int = 40,
) -> list[Chunk]:
    """Split each page's text into overlapping word windows.

    Overlap keeps sentences that straddle a boundary retrievable from at least
    one chunk. Chunking per page lets us cite the source page for every chunk.
    """
    chunks: list[Chunk] = []
    step = max(1, chunk_words - overlap_words)
    idx = 0
    for page_no, text in pages:
        words = text.split()
        if not words:
            continue
        for start in range(0, len(words), step):
            window = words[start : start + chunk_words]
            if not window:
                continue
            chunks.append(Chunk(text=" ".join(window), page=page_no, index=idx))
            idx += 1
            if start + chunk_words >= len(words):
                break  # last window on this page already covers the tail
    return chunks
