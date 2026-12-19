# Handover (updated: 2026-12-18)

## Where we are

Spec v1.0, decisions D-001 to D-022, flows in `docs/flow.md`. Slice 1 is committed. **Slice 2 (chats + documents) is built and checked by Claude, not committed yet**; it waits for Harshal's browser checklist. The landing page / collapsible sidebar changes (D-020) are in the same uncommitted set.

## Done

- 2026-12-18: Reviewed the old app; agreed the spec, decisions, flows and this slice plan. Created CLAUDE.md and the docs.
- 2026-12-18: Slice 1 (foundation + auth) built, checked and committed by Harshal.
- 2026-12-18: Landing page, `components/shared.tsx`, collapsible sidebar (D-020).
- 2026-12-18: Slice 2 built (D-021):
  - Backend: `core/storage.py`, `chats/` and `documents/` schemas/service/router, `documents/ingest.py`, `rag/embeddings.py`, startup in `main.py` (load models, fail interrupted documents).
  - Frontend: `chatsApi.ts`, `ChatPage.tsx`, `ChatList.tsx` (sidebar), `documentsApi.ts`, `DocumentsPanel.tsx`, shadcn `alert-dialog`, route `/chats/:chatId`.
  - Checked: 40 tests pass (real Docling on a Markdown fixture; storage and embeddings faked), ruff, `alembic check`, `npm run build` + `lint`. Real end-to-end over HTTP with the real Supabase bucket: PDF, DOCX, MD, TXT all reach `ready` (PDF has page numbers), view links work (PDF inline, others download), a fake PDF is refused with 415, deleting the chat empties the bucket.
  - Not checked by Claude: the UI in the browser (Chrome extension was not connected).
- 2026-12-19: switched embeddings to bge-base-en-v1.5 (D-022, migration `b7d2e5f8a913`, applied locally), PDF limit 200 pages + 800 chunks per document. 41 tests pass; real end-to-end: 5 files incl. a 21-page PDF ready in 53 s.

## In progress (exact next step)

- **Harshal:** restart the backend (`uv run fastapi dev app/main.py`; ~15 s start), run the Slice 2 browser checklist, then commit. On another machine run `uv run alembic upgrade head` first (vector size changed).
- **Then:** plan Slice 3 (ask: hybrid search + RRF + reranker, Groq streaming, citations).

## Slices

Rules: each slice works from UI to API to DB and is testable in the browser; freeze the scope after "go"; update spec/decisions before code; finish with Harshal's checklist and a commit. 4 slices in total.

1. **Foundation + auth** (done, committed on `restructure`)
   - Delete the old backend, runtime folders and old frontend `src/`.
   - Backend: `backend/` with uv, `core/` (config, database, errors), all 5 tables in the first Alembic migration (pgvector, indexes), auth (register, login, me; JWT + Argon2id), `GET /api/health`, pytest, `scripts/seed.py`.
   - Frontend: Vite + React 19 + Tailwind 4 + shadcn/ui, router + guards, RTK Query base API, login/register pages, `AppLayout`, dashboard placeholder, settings (theme), 404.
2. **Chats + documents** (built, waiting for checklist + commit): chats CRUD + sidebar; Supabase signed upload → complete → Docling → chunks → bge-base embeddings → pgvector; status polling; view-url; delete.
3. **Ask**: hybrid search + RRF + reranker, Groq streaming over SSE, citations + sources panel, web search toggle, model picker, auto title, stop.
4. **Dashboard + finish**: dashboard endpoint + page, Ctrl+K palette, `scripts/eval_retrieval.py` with a question set, README rewrite.

## Known issues / notes

- The README still describes the old app; rewritten in Slice 4.
- Indexing runs inside the API process (BackgroundTasks). Every `fastapi dev` reload restarts it, so a document that is indexing while you edit backend code becomes `failed` ("interrupted"); upload it again.
- The chat list is hidden on small screens (top bar only); reach chats from desktop for now. The Slice 4 dashboard lists recent chats.
- Groq free-tier limits are changing (reports of ~100 requests per day per model from 2026-12-14). Check the Limits page in the Groq console before Slice 3.
