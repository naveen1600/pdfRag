"""3/4) Embedding — local sentence-transformers model.

Used both to embed PDF chunks at index time and to embed the query at
search time, so the two vector spaces match.
"""

from __future__ import annotations

import os
import threading

import numpy as np

_MODEL_NAME = os.environ.get("EMBED_MODEL", "all-MiniLM-L6-v2")
_model = None
_model_lock = threading.Lock()
_preload_started = False


def _get_model():
    """Load the embedding model once, lazily (first call downloads it)."""
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:  # re-check: another thread may have just finished
                from sentence_transformers import SentenceTransformer

                _model = SentenceTransformer(_MODEL_NAME)
    return _model


def is_model_ready() -> bool:
    return _model is not None


def preload_model_in_background() -> None:
    """Kick off model loading on a background thread so it's ready before the
    first real request needs it, without blocking server startup."""
    global _preload_started
    if _preload_started:
        return
    _preload_started = True
    threading.Thread(target=_get_model, daemon=True).start()


def embed_texts(texts: list[str]) -> np.ndarray:
    """Return L2-normalized embeddings so a dot product == cosine similarity."""
    model = _get_model()
    vecs = model.encode(
        texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return np.asarray(vecs, dtype=np.float32)
