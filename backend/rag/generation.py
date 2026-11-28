"""6) Answer generation — send retrieved chunks + the question to Gemini.

This module only turns (query, retrieved chunks) into an answer string. It
doesn't know how the chunks were retrieved — that's the retrieval module's job.
"""

from __future__ import annotations

import os
import time

from .chunking import Chunk

_GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

_SYSTEM = """
You are a question-answering assistant.

Answer the user's question using only the provided text chunks. Internally identify the relevant chunks and combine their information into one clear, coherent response.

Return only the final answer. Write in natural paragraph form using complete sentences. Do not use bullet points, numbered lists, headings, step labels, or an outline.

If the provided excerpts do not contain enough information to answer the question, say so plainly instead of guessing.
""".strip()


def generate_answer(query: str, hits: list[tuple[Chunk, float]]) -> str:
    """Send the query + retrieved chunks to Gemini and return its answer text."""
    from google import genai
    from google.genai import types

    context = "\n\n".join(
        f"[Excerpt {n} — page {chunk.page}]\n{chunk.text}"
        for n, (chunk, _score) in enumerate(hits, start=1)
    )
    user_content = f"PDF excerpts:\n\n{context}\n\n---\n\nQuestion: {query}"

    client = genai.Client()  # reads GEMINI_API_KEY (or GOOGLE_API_KEY) from the env
    t0 = time.perf_counter()
    resp = client.models.generate_content(
        model=_GEMINI_MODEL,
        contents=user_content,
        config=types.GenerateContentConfig(system_instruction=_SYSTEM),
    )
    print(f"[rag] gemini call ({_GEMINI_MODEL}) took {time.perf_counter() - t0:.2f}s")
    return resp.text or ""
