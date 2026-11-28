"""FastAPI app: serves the built React frontend and the RAG API on one server.

Build the frontend once (or after UI changes):
    cd frontend && npm install && npm run build

Then run the server from the project root:
    uvicorn backend.main:app --reload
Open http://127.0.0.1:8000

For frontend development with hot reload, run `npm run dev` inside frontend/
instead (Vite dev server on :5173, proxies /api to this server on :8000) and
you don't need `npm run build` until you're done iterating.

Every visitor's browser has its own random session id (frontend/src/api.js),
sent as the X-Session-Id header, so each person only sees their own chats.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import os
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .rag import embeddings, pipeline

MAX_UPLOAD_MB = 20

# Browser-closed cleanup: once a visitor has no tab of the app open, their
# documents, chats and embeddings are wiped.
# Each tab has an id and pings /api/heartbeat every 15s (frontend/src/App.jsx).
# When a tab closes it sends /api/goodbye. Once a session has no tabs left,
# the server waits CLOSE_GRACE seconds and then wipes it. The grace is there
# because a refresh also sends goodbye, then a new heartbeat a moment later.
# TAB_STALE_AFTER catches tabs that vanish without a goodbye (crash, killed
# browser). It must stay well above 60s, because browsers throttle timers in
# background tabs to about once a minute.
CLOSE_GRACE = 5
TAB_STALE_AFTER = 90
_tabs: dict[str, dict[str, float]] = {}  # session -> {tab id -> last heartbeat}
_empty_since: dict[str, float] = {}  # session -> when its last tab went away


def _mark_if_empty(sid: str, now: float) -> None:
    if not _tabs.get(sid):
        _tabs.pop(sid, None)
        _empty_since.setdefault(sid, now)


async def _wipe_when_browser_gone() -> None:
    while True:
        await asyncio.sleep(1)
        now = time.monotonic()
        for sid, tabs in list(_tabs.items()):
            for tab_id, seen in list(tabs.items()):
                if now - seen > TAB_STALE_AFTER:
                    del tabs[tab_id]
            _mark_if_empty(sid, now)
        # A session holding data with no open tab at all (e.g. after a server
        # restart lost the tab list) also counts as closed.
        for sid in pipeline.sessions():
            if sid not in _tabs:
                _empty_since.setdefault(sid, now)
        for sid, since in list(_empty_since.items()):
            if now - since > CLOSE_GRACE:
                del _empty_since[sid]
                await asyncio.to_thread(pipeline.wipe_session, sid)
                print(f"[rag] session {sid[:8]}… closed — deleted its documents and chats")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Start loading the embedding model now, on a background thread, so it's
    # likely already warm by the first real upload — without blocking the
    # server from accepting connections (which would hang the frontend on
    # every request, including the one serving its own loading screen).
    embeddings.preload_model_in_background()
    watcher = asyncio.create_task(_wipe_when_browser_gone())
    yield
    watcher.cancel()


app = FastAPI(title="PDF RAG", lifespan=lifespan)

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

_SID_RE = re.compile(r"^[0-9a-f]{32}$")


def _check_sid(sid: str | None) -> str:
    if not sid or not _SID_RE.match(sid):
        raise HTTPException(400, "Missing or invalid session id.")
    return sid


def session_id(x_session_id: str | None = Header(default=None)) -> str:
    return _check_sid(x_session_id)


Session = Depends(session_id)


class UploadRequest(BaseModel):
    filename: str
    data: str  # base64-encoded PDF bytes


@app.post("/api/upload")
async def upload(payload: UploadRequest, sid: str = Session) -> dict:
    # Sent as base64 in a JSON body rather than multipart/form-data: some
    # HTTP proxies (e.g. VS Code's port-forwarding tunnel) don't reliably
    # relay multipart file uploads through to the local server, while plain
    # JSON POSTs go through fine.
    if not payload.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a .pdf file.")
    if len(payload.data) > MAX_UPLOAD_MB * 1024 * 1024 * 4 // 3 + 4:
        raise HTTPException(413, f"PDFs larger than {MAX_UPLOAD_MB} MB aren't supported.")
    try:
        data = base64.b64decode(payload.data)
    except binascii.Error:
        raise HTTPException(400, "Invalid file data.")
    if not data:
        raise HTTPException(400, "The uploaded file is empty.")
    try:
        # build_index is CPU-bound (parsing/chunking/embedding) — run it off
        # the event loop so a slow upload doesn't stall every other request
        # (status polls, chat list, etc.) while it's working.
        chat = await asyncio.to_thread(pipeline.build_index, sid, data, payload.filename)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"filename": chat.filename, "chunks": chat.chunks, "chat_id": chat.chat_id}


class Query(BaseModel):
    question: str
    k: int = 4


@app.post("/api/query")
def query(q: Query, sid: str = Session) -> dict:
    if not q.question.strip():
        raise HTTPException(400, "Question is empty.")
    if pipeline.get_active_document(sid) is None:
        raise HTTPException(409, "No PDF indexed yet. Upload one first.")
    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        raise HTTPException(
            500, "GEMINI_API_KEY is not set on the server environment."
        )
    return pipeline.answer(sid, q.question, k=max(1, min(q.k, 10)))


@app.get("/api/status")
def status(sid: str = Session) -> dict:
    active = pipeline.get_active_document(sid)
    return {
        "ready": active is not None,
        "filename": active.filename if active else "",
        "chunks": active.chunks if active else 0,
        "has_api_key": bool(
            os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        ),
    }


@app.post("/api/documents/deactivate")
def deactivate(sid: str = Session) -> dict:
    pipeline.clear_active_document(sid)
    return {"ready": False}


# Heartbeat and goodbye take the session id as a query parameter instead of a
# header, because navigator.sendBeacon (used for goodbye) can't set headers.
@app.post("/api/heartbeat")
def heartbeat(session: str, tab: str) -> dict:
    sid = _check_sid(session)
    _tabs.setdefault(sid, {})[tab] = time.monotonic()
    _empty_since.pop(sid, None)
    return {"ok": True}


@app.post("/api/goodbye")
def goodbye(session: str, tab: str) -> dict:
    sid = _check_sid(session)
    _tabs.get(sid, {}).pop(tab, None)
    _mark_if_empty(sid, time.monotonic())
    return {"ok": True}


@app.get("/api/model-status")
def model_status() -> dict:
    return {"ready": embeddings.is_model_ready()}


@app.get("/api/chats")
def chats(sid: str = Session) -> dict:
    return {
        "chats": [
            {
                "chat_id": c.chat_id,
                "filename": c.filename,
                "chunks": c.chunks,
                "created_at": c.created_at,
                "turn_count": len(c.turns),
            }
            for c in reversed(pipeline.list_chats(sid))  # most recent first
        ]
    }


@app.post("/api/chats/{chat_id}/select")
def select_chat(chat_id: str, sid: str = Session) -> dict:
    try:
        chat = pipeline.select_chat(sid, chat_id)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return {
        "chat_id": chat.chat_id,
        "filename": chat.filename,
        "chunks": chat.chunks,
        "turns": [
            {
                "question": t.question,
                "answer": t.answer,
                "sources": t.sources,
            }
            for t in chat.turns
        ],
    }


@app.delete("/api/chats/{chat_id}")
def delete_chat(chat_id: str, sid: str = Session) -> dict:
    try:
        pipeline.delete_chat(sid, chat_id)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return {"deleted": chat_id}


# Serve the built React app last, so this catch-all doesn't shadow the
# /api/* routes above (FastAPI matches routes in registration order).
if FRONTEND_DIST.exists():

    @app.get("/{full_path:path}")
    def spa(full_path: str) -> FileResponse:
        # Serve a real static file (JS/CSS/favicon/etc.) if the path matches
        # one; otherwise fall back to index.html so the frontend's own
        # client-side routing (e.g. /chat/<id>) can render — this is what
        # makes direct navigation and page refresh on those URLs work,
        # instead of 404ing.
        candidate = (FRONTEND_DIST / full_path).resolve()
        if (
            full_path
            and candidate.is_file()
            and FRONTEND_DIST.resolve() in candidate.parents
        ):
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")

else:

    @app.get("/{full_path:path}")
    def frontend_not_built(_full_path: str) -> dict:
        raise HTTPException(
            404,
            "Frontend isn't built yet. Run `cd frontend && npm install && "
            "npm run build`, then restart the server.",
        )
