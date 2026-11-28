"""5) Retrieval — in-memory Chroma collections + top-k cosine similarity search.

Each browser session gets its own collection, so visitors never see each
other's documents. Chunks are tagged with a doc_id in their metadata, and
search() is always scoped to one document via a doc_id filter, so a
session's documents never bleed into each other's results either.

The client is in-memory (nothing written to disk): data lives until the
session is dropped or the server restarts.
"""

from __future__ import annotations

import chromadb

from .chunking import Chunk
from .embeddings import embed_texts

_client = chromadb.EphemeralClient()


def _name(sid: str) -> str:
    return f"s_{sid}"


def _collection(sid: str):
    return _client.get_or_create_collection(
        name=_name(sid), metadata={"hnsw:space": "cosine"}
    )


def add_chunks(sid: str, doc_id: str, chunks: list[Chunk]) -> None:
    """Embed and store every chunk of a newly uploaded document."""
    embeddings = embed_texts([c.text for c in chunks])
    _collection(sid).add(
        ids=[f"{doc_id}_{c.index}" for c in chunks],
        embeddings=embeddings.tolist(),
        documents=[c.text for c in chunks],
        metadatas=[{"doc_id": doc_id, "page": c.page, "index": c.index} for c in chunks],
    )


def delete_chunks(sid: str, doc_id: str) -> None:
    """Remove every chunk embedding belonging to a document."""
    _collection(sid).delete(where={"doc_id": doc_id})


def drop_session(sid: str) -> None:
    """Delete all of a session's embeddings."""
    try:
        _client.delete_collection(_name(sid))
    except Exception:
        pass  # the session never uploaded anything


def search(sid: str, doc_id: str, query: str, k: int = 4) -> list[tuple[Chunk, float]]:
    """Embed the query and return the k closest chunks from one document."""
    q = embed_texts([query])[0]
    res = _collection(sid).query(
        query_embeddings=[q.tolist()],
        n_results=k,
        where={"doc_id": doc_id},
    )

    hits: list[tuple[Chunk, float]] = []
    for doc_text, meta, dist in zip(
        res["documents"][0], res["metadatas"][0], res["distances"][0]
    ):
        chunk = Chunk(text=doc_text, page=meta["page"], index=meta["index"])
        score = 1.0 - dist  # cosine space: distance = 1 - cosine_similarity
        hits.append((chunk, score))
    return hits
