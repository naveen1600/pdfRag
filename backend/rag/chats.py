"""Chat history, per browser session — one chat per uploaded document, holding
every question/answer turn asked in it. Uploading a PDF starts a new chat and
makes it active; asking a question appends a turn to whichever chat is active;
selecting an old chat reactivates it (and its document) so follow-ups
continue that same thread instead of starting a new one.

Kept in memory, keyed by session id, like store.py.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Turn:
    question: str
    answer: str
    sources: list[dict]
    asked_at: str


@dataclass
class Chat:
    chat_id: str
    doc_id: str
    filename: str
    chunks: int
    created_at: str
    turns: list[Turn] = field(default_factory=list)


@dataclass
class _Store:
    chats: list[Chat] = field(default_factory=list)
    active_chat_id: str | None = None


_stores: dict[str, _Store] = {}


def _get(sid: str) -> _Store:
    return _stores.setdefault(sid, _Store())


def _find(store: _Store, chat_id: str | None) -> Chat | None:
    return next((c for c in store.chats if c.chat_id == chat_id), None)


def drop_session(sid: str) -> None:
    _stores.pop(sid, None)


def create_chat(sid: str, doc_id: str, filename: str, chunks: int) -> Chat:
    """Start a new chat for a freshly uploaded document, and make it active."""
    store = _get(sid)
    chat = Chat(
        chat_id=uuid.uuid4().hex,
        doc_id=doc_id,
        filename=filename,
        chunks=chunks,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    store.chats.append(chat)
    store.active_chat_id = chat.chat_id
    return chat


def add_turn(sid: str, question: str, answer: str, sources: list[dict]) -> Chat | None:
    """Append a Q&A turn to the currently active chat, if any."""
    store = _get(sid)
    chat = _find(store, store.active_chat_id)
    if chat is None:
        return None
    chat.turns.append(
        Turn(
            question=question,
            answer=answer,
            sources=sources,
            asked_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    return chat


def list_chats(sid: str) -> list[Chat]:
    return list(_stores[sid].chats) if sid in _stores else []


def get_active_chat(sid: str) -> Chat | None:
    store = _get(sid)
    return _find(store, store.active_chat_id)


def activate_chat(sid: str, chat_id: str) -> Chat:
    """Make an existing chat the active one. Raises if chat_id is unknown."""
    store = _get(sid)
    chat = _find(store, chat_id)
    if chat is None:
        raise ValueError(f"Unknown chat id: {chat_id}")
    store.active_chat_id = chat_id
    return chat


def clear_active_chat(sid: str) -> None:
    if sid in _stores:
        _stores[sid].active_chat_id = None


def delete_chat(sid: str, chat_id: str) -> Chat | None:
    """Remove a chat from history. Clears active_chat_id if it matches.

    Returns the removed chat (so the caller can also clean up its document),
    or None if chat_id was unknown.
    """
    store = _get(sid)
    chat = _find(store, chat_id)
    if chat is None:
        return None
    store.chats = [c for c in store.chats if c.chat_id != chat_id]
    if store.active_chat_id == chat_id:
        store.active_chat_id = None
    return chat
