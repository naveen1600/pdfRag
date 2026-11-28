"""Shared debug helper — dump any pipeline stage's output to a file for
manual inspection, instead of building a UI for it.

Call `dump(name, items)` at any point in the pipeline you want to see the
data at that stage. Writes to debug/<name>.txt, one item per section.
Pass a `formatter` if the default repr() isn't readable enough for what
you're inspecting.

Example usage (add these wherever you want to look at that stage):

    from .debug import dump

    dump("pages", pages, lambda p: f"(page {p[0]})\\n{p[1]}")
    dump("chunks", chunks, lambda c: f"(page {c.page})\\n{c.text}")
    dump("hits", hits, lambda h: f"(page {h[0].page}, score {h[1]:.3f})\\n{h[0].text}")
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from pathlib import Path

DEBUG_DIR = Path("debug")

# Off unless RAG_DEBUG=1 is set: dumps contain users' PDF text, which
# shouldn't land on disk on a shared server.
ENABLED = os.environ.get("RAG_DEBUG") == "1"


def dump(name: str, items: Iterable, formatter: Callable[[object], str] = repr) -> None:
    """Write each item in `items` to debug/<name>.txt, one per section."""
    if not ENABLED:
        return
    DEBUG_DIR.mkdir(parents=True, exist_ok=True)
    path = DEBUG_DIR / f"{name}.txt"
    with path.open("w", encoding="utf-8") as f:
        for i, item in enumerate(items, start=1):
            f.write(f"--- {name} {i} ---\n{formatter(item)}\n\n")
