# Handover (updated: 2026-12-20)

## Where we are

Spec v1.0, decisions D-001 to D-023, flows in `docs/flow.md`. Slices 1 and 2 are committed. The GPU change (D-023) is made but not committed: it waits for `uv sync` and Harshal's check. Next: plan Slice 3.

## Done

- 2026-12-18: Reviewed the old app; agreed the spec, decisions, flows and this slice plan. Created CLAUDE.md and the docs.
- 2026-12-18: Slice 1 (foundation + auth) built, checked and committed by Harshal.
- 2026-12-18: Landing page, `components/shared.tsx`, collapsible sidebar (D-020).
- 2026-12-18: Slice 2 built (D-021):
  - Backend: `core/storage.py`, `chats/` and `documents/` schemas/service/router, `documents/ingest.py`, `rag/embeddings.py`, startup in `main.py` (load models, fail interrupted documents).
  - Frontend: `chatsApi.ts`, `ChatPage.tsx`, `ChatList.tsx` (sidebar), `documentsApi.ts`, `DocumentsPanel.tsx`, shadcn `alert-dialog`, route `/chats/:chatId`.
  - Checked: tests, ruff, `alembic check`, `npm run build` + `lint`, real end-to-end with the Supabase bucket (PDF, DOCX, MD, TXT reach `ready`; view links; 415 for a fake PDF; deleting a chat empties the bucket).
- 2026-12-19: switched embeddings to bge-base-en-v1.5 (D-022, migration `b7d2e5f8a913`), PDF limit 200 pages + 800 chunks per document. 41 tests pass. Committed by Harshal with Slice 2.
- 2026-12-20: hosting decided: Oracle Cloud Always Free, CPU only (D-015). Measured RAM: ~1 GB at startup, ~1.6 GB peak while converting a 53-page PDF.
- 2026-12-20: GPU on the laptop, CPU on the server (D-023): `pyproject.toml` uses PyTorch's CUDA build on Windows and the CPU build on Linux/macOS (uv platform markers; `uv.lock` checked: `+cu132` for win32, `+cpu` for Linux); `embeddings.py` no longer forces the CPU; Docling already uses `auto`; `main.py` logs the device. Benchmark on the 53-page PDF: ~172 s CPU vs ~42 s GPU.

## In progress (exact next step)

- **Harshal:** stop the backend, then `cd backend && uv sync` (installs CUDA torch, ~2.5 GB), `uv run pytest`, start the backend: the log must say `Embedding model loaded on cuda:0`. Upload a PDF: a 53-page file should be ready in ~45 s. Then commit.
- **Then:** plan Slice 3.

## Slices

Rules: each slice works from UI to API to DB and is testable in the browser; freeze the scope after "go"; update spec/decisions before code; finish with Harshal's checklist and a commit. 4 slices in total.

1. **Foundation + auth** (done, committed on `restructure`)
   - Delete the old backend, runtime folders and old frontend `src/`.
   - Backend: `backend/` with uv, `core/` (config, database, errors), all 5 tables in the first Alembic migration (pgvector, indexes), auth (register, login, me; JWT + Argon2id), `GET /api/health`, pytest, `scripts/seed.py`.
   - Frontend: Vite + React 19 + Tailwind 4 + shadcn/ui, router + guards, RTK Query base API, login/register pages, `AppLayout`, dashboard placeholder, settings (theme), 404.
2. **Chats + documents** (done, committed): chats CRUD + sidebar; Supabase signed upload → complete → Docling → chunks → bge-base embeddings → pgvector; status polling; view-url; delete.
3. **Full application** (the last feature slice):
   - Ask: hybrid search (pgvector + full-text) + RRF + reranker, Groq streaming over SSE, citations + sources panel, web search toggle, model picker, auto title, stop.
   - Dashboard endpoint + page, Ctrl+K palette.
   - Input from the 2026-12-20 walkthrough: the `simple` full-text config with all-words matching found 0 hits for "What are the limitations of BERT?", and any-word matching ranked stopword noise first, so keyword search needs stopword handling (options when planning), and the reranker is needed to fix the RRF order.
4. **Deployment + eval + speed check**:
   - Oracle Always Free VM (D-015): check torch + Docling on ARM first; Postgres + pgvector, HTTPS, the frontend build, environment variables.
   - `seed.py`: a sample chat with documents already indexed, for demos.
   - `scripts/eval_retrieval.py` with a question set (also decides the reranker question in D-010).
   - Speed check: first token in about 2 s (spec 5.2) on the server's CPU.
   - README rewrite.

## Known issues / notes

- The README still describes the old app; rewritten in Slice 4.
- Indexing runs inside the API process (BackgroundTasks). Every `fastapi dev` reload restarts it, so a document that is indexing while you edit backend code becomes `failed` ("interrupted"); upload it again.
- The chat list is hidden on small screens (top bar only); reach chats from desktop for now. The Slice 3 dashboard lists recent chats.
- Groq free-tier limits are changing (reports of ~100 requests per day per model from 2026-12-14). Check the Limits page in the Groq console before Slice 3.
- Docling with OCR off loses formulas that are images (a perplexity formula slide came out empty) and keeps odd bullet glyphs (`�`) from some fonts. Accepted for now (D-008).
