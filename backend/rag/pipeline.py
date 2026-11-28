"""Pipeline orchestration: parse -> chunk -> embed -> search -> answer.

This is the module the rest of the app imports from. It wires together the
individual stages (parsing, chunking, embeddings, retrieval, generation)
without containing any of their implementation details itself.

Every function takes a session id (`sid`) — one per browser — so each
visitor has their own private documents and chats.
"""

from __future__ import annotations

import time
import uuid

from . import chats, retrieval, store
from .chats import Chat
from .chunking import chunk_pages
from .debug import dump
from .generation import generate_answer
from .parsing import parse_pdf

__all__ = [
    "build_index",
    "answer",
    "get_active_document",
    "clear_active_document",
    "list_chats",
    "select_chat",
    "delete_chat",
    "sessions",
    "wipe_session",
]


def build_index(sid: str, data: bytes, filename: str) -> Chat:
    """Run parse -> chunk -> embed, store it, and start a new active chat."""
    pages = parse_pdf(data)
    if not pages:
        raise ValueError(
            "No extractable text found. This may be a scanned/image-only PDF "
            "(OCR would be required)."
        )
    dump("pages", pages, lambda p: f"(page {p[0]})\n{p[1]}")
    chunks = chunk_pages(pages)

    doc_id = uuid.uuid4().hex
    retrieval.add_chunks(sid, doc_id, chunks)
    store.add_document(sid, doc_id, filename, len(chunks))
    return chats.create_chat(sid, doc_id, filename, len(chunks))


def answer(sid: str, query: str, k: int = 4) -> dict:
    """Retrieve the k closest chunks from the active document, have Gemini
    answer, and append the turn to whichever chat is currently active."""
    active = store.get_active_document(sid)
    if active is None:
        raise RuntimeError("No PDF indexed yet. Upload one first.")

    t0 = time.perf_counter()
    hits = retrieval.search(sid, active.doc_id, query, k=k)
    print(f"[rag] search took {time.perf_counter() - t0:.2f}s")

    text = generate_answer(query, hits)

    sources = [
        {
            "excerpt": n,
            "page": chunk.page,
            "score": round(score, 3),
            "preview": chunk.text[:240] + ("…" if len(chunk.text) > 240 else ""),
        }
        for n, (chunk, score) in enumerate(hits, start=1)
    ]

    chats.add_turn(sid, query, text, sources)

    return {"answer": text, "sources": sources}


def get_active_document(sid: str):
    return store.get_active_document(sid)


def clear_active_document(sid: str) -> None:
    store.clear_active_document(sid)
    chats.clear_active_chat(sid)


def list_chats(sid: str) -> list[Chat]:
    return chats.list_chats(sid)


def select_chat(sid: str, chat_id: str) -> Chat:
    """Reactivate a chat's document and make the chat itself active, so
    follow-up questions append to this same thread. Returns the full
    transcript."""
    chat = chats.activate_chat(sid, chat_id)
    store.set_active_document(sid, chat.doc_id)
    return chat


def delete_chat(sid: str, chat_id: str) -> None:
    """Delete a chat and its underlying document + embeddings entirely.

    Chats and documents are 1:1 in this app, so removing a chat means the
    whole uploaded PDF and its history goes with it.
    """
    chat = chats.delete_chat(sid, chat_id)
    if chat is None:
        raise ValueError(f"Unknown chat id: {chat_id}")
    store.delete_document(sid, chat.doc_id)
    retrieval.delete_chunks(sid, chat.doc_id)


def sessions() -> list[str]:
    """Session ids that currently hold any data."""
    return store.sessions()


def wipe_session(sid: str) -> None:
    """Delete every document, chat and embedding belonging to one session."""
    retrieval.drop_session(sid)
    store.drop_session(sid)
    chats.drop_session(sid)
