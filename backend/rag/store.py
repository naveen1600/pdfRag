"""Document metadata, per browser session — the list of uploaded documents,
and which one is currently "active" for search. Chroma (retrieval.py) holds
the actual chunk embeddings; this tracks document identity.

Everything is kept in memory, keyed by session id, so each visitor only ever
sees their own documents and nothing is written to disk. drop_session() is
called when the visitor closes the app (see backend/main.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class DocumentMeta:
    doc_id: str
    filename: str
    uploaded_at: str
    chunks: int


@dataclass
class _Store:
    documents: list[DocumentMeta] = field(default_factory=list)
    active_doc_id: str | None = None


_stores: dict[str, _Store] = {}


def _get(sid: str) -> _Store:
    return _stores.setdefault(sid, _Store())


def sessions() -> list[str]:
    """Session ids that currently hold any documents."""
    return [sid for sid, s in _stores.items() if s.documents]


def drop_session(sid: str) -> None:
    _stores.pop(sid, None)


def add_document(sid: str, doc_id: str, filename: str, chunks: int) -> None:
    """Register a newly indexed document and make it the active one."""
    store = _get(sid)
    store.documents.append(
        DocumentMeta(
            doc_id=doc_id,
            filename=filename,
            uploaded_at=datetime.now(timezone.utc).isoformat(),
            chunks=chunks,
        )
    )
    store.active_doc_id = doc_id


def list_documents(sid: str) -> list[DocumentMeta]:
    return _get(sid).documents


def get_active_document(sid: str) -> DocumentMeta | None:
    store = _stores.get(sid)
    if store is None or store.active_doc_id is None:
        return None
    return next((d for d in store.documents if d.doc_id == store.active_doc_id), None)


def set_active_document(sid: str, doc_id: str) -> DocumentMeta:
    """Switch which document is searched by default. Raises if doc_id is unknown."""
    store = _get(sid)
    doc = next((d for d in store.documents if d.doc_id == doc_id), None)
    if doc is None:
        raise ValueError(f"Unknown document id: {doc_id}")
    store.active_doc_id = doc_id
    return doc


def clear_active_document(sid: str) -> None:
    """Deselect the active document without deleting anything from history."""
    if sid in _stores:
        _stores[sid].active_doc_id = None


def delete_document(sid: str, doc_id: str) -> None:
    """Remove a document from the registry. Clears active_doc_id if it matches."""
    store = _get(sid)
    store.documents = [d for d in store.documents if d.doc_id != doc_id]
    if store.active_doc_id == doc_id:
        store.active_doc_id = None
