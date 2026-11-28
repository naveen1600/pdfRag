---
title: PDF RAG
emoji: 📄
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# PDF RAG

A minimal Retrieval-Augmented Generation app for a single PDF, with a React frontend.

Each visitor's browser has its own private chats. Everything is kept in memory
only, and a visitor's documents and chats are deleted a few seconds after they
close their last tab of the app (or after ~90s if the browser crashes).

## Deploy to Hugging Face Spaces

1. Create a Space at https://huggingface.co/new-space — pick **Docker** as the SDK
   (blank template) and the free **CPU basic** hardware.
2. In the Space's **Settings → Variables and secrets**, add a **secret** named
   `GEMINI_API_KEY` with your key.
3. Push this folder to the Space's git repo (see the Space page for the URL;
   use an HF access token with write permission as the password):
   ```bash
   git init
   git remote add space https://huggingface.co/spaces/<you>/<space-name>
   git add . && git commit -m "Deploy"
   git push --force space HEAD:main
   ```
4. The Space builds the `Dockerfile` (a few minutes the first time), then the
   app is live at `https://<you>-<space-name>.hf.space`.

Pipeline (the six steps):

1. **Parse** the PDF → text per page (`pypdf`)
2. **Chunk** the text into overlapping word windows
3. **Embed** every chunk locally (`sentence-transformers`, `all-MiniLM-L6-v2`)
4. **Embed the query** with the same model
5. **Retrieve** the top-k closest chunks (cosine similarity over an in-memory NumPy matrix)
6. **Answer** by sending those chunks + the question to **Gemini** (`gemini-2.5-flash`)

FastAPI serves both the `/api/*` routes and the built React app from one process.

## Setup

```bash
# 1. Create a virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows (PowerShell/CMD)
# source .venv/bin/activate   # macOS/Linux

# 2. Install backend dependencies
pip install -r requirements.txt

# 3. Build the frontend (once, or after UI changes)
cd frontend
npm install
npm run build
cd ..

# 4. Set your Gemini API key (used only for step 6, get one at aistudio.google.com/apikey)
setx GEMINI_API_KEY "AIza..."     # Windows, then reopen the shell
# export GEMINI_API_KEY="AIza..." # macOS/Linux

# 5. Run
uvicorn backend.main:app --reload
```

Open http://127.0.0.1:8000 , upload a PDF, and ask questions.

### Frontend development (hot reload)

Instead of rebuilding after every UI tweak, run the Vite dev server alongside FastAPI:

```bash
# terminal 1 — backend (must have GEMINI_API_KEY set, as above)
uvicorn backend.main:app --reload

# terminal 2 — frontend with hot reload
cd frontend
npm run dev
```

Open http://127.0.0.1:5173 — Vite proxies `/api/*` requests to FastAPI on `:8000`
(see `frontend/vite.config.js`). Run `npm run build` once you're done, so the
FastAPI server on `:8000` also serves the latest version directly.

> The first upload downloads the embedding model (~90 MB) and caches it locally.
> Later uploads are fast. Embeddings and the answer both use a text PDF — scanned
> image-only PDFs would need OCR first.

## Notes / knobs

- **Chunk size / overlap** — `chunk_pages()` in `backend/rag/chunking.py` (`chunk_words`, `overlap_words`).
- **k (chunks retrieved)** — passed from the frontend; capped at 10 server-side.
- **Embedding model** — set `EMBED_MODEL` env var to swap the sentence-transformers model.
- **Gemini model** — set `GEMINI_MODEL` env var to swap models (e.g. `gemini-2.5-pro` for higher quality).
- **One PDF at a time** — the in-memory index is replaced on each upload. For
  persistence / multiple PDFs, swap the NumPy index for a vector DB (e.g. Chroma).

## Project layout

```
backend/
  main.py         FastAPI app + API routes, serves frontend/dist/
  rag/
    pipeline.py   main entry point — orchestrates the stages below
    parsing.py    1) PDF -> text per page
    chunking.py   2) text -> overlapping word-window chunks
    embeddings.py 3/4) local sentence-transformers embeddings
    retrieval.py  5) in-memory index + top-k cosine similarity search
    generation.py 6) sends retrieved chunks + question to Gemini
frontend/
  src/
    App.jsx     upload + ask UI (React components + state)
    App.css     styles
    main.jsx    React entry point
  vite.config.js  dev-server proxy (/api -> :8000) + build output
  dist/         built static files FastAPI serves (created by `npm run build`)
requirements.txt
```
