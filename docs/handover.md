# Handover (updated: 2026-12-18)

## Where we are

The rebuild of DocuMind AI is specified (`docs/spec.md` v1.0, decisions D-001 to D-019, flows in `docs/flow.md`) and **Slice 1 code is written** on branch `restructure` (not committed yet). The old app is deleted (D-016).

## Done

- 2026-12-18: Reviewed the old app; agreed the spec, decisions, flows and this slice plan. Created CLAUDE.md and the docs.

## In progress (exact next step)

**Slice 1 is being built** (Harshal said "go" on 2026-12-18).

- pgvector v1.0.0 is installed into the local PostgreSQL 18 (built with Visual Studio Build Tools `nmake`, installed by Harshal as admin).
- Database: `documindAI` (local), used for development **and** tests (D-017).
- Written and checked: backend (core, auth, all 5 table models, hand-written first migration `a1f3c9d2e4b7`, tests, seed); `ruff check` passes. Frontend in FreelanceHub's style (D-019: axios + `axiosBaseQuery`, token-only slice, react-hook-form rules, router guards, auth pages, layout, dashboard placeholder, settings, 404); `npm run build` and `npm run lint` pass.
- Verified by Claude: `alembic upgrade head` + `alembic check` (models = migration), 13 tests pass and leave no rows, seed user created, CORS preflight allows `http://localhost:5173` and rejects other origins, login over HTTP returns a JWT.
- **Exact next step:** Harshal's browser checklist (Slice 1 plan), then commit on `restructure`.

## Slices

Rules: each slice works from UI to API to DB and is testable in the browser; freeze the scope after "go"; update spec/decisions before code; finish with Harshal's checklist and a commit. 4 slices in total.

1. **Foundation + auth** (in progress, branch `restructure`)
   - Delete the old backend, runtime folders and old frontend `src/`.
   - Backend: `backend/` with uv, `core/` (config, database, errors), all 5 tables in the first Alembic migration (pgvector, indexes), auth (register, login, me; JWT + Argon2id), `GET /api/health`, pytest, `scripts/seed.py`.
   - Frontend: Vite + React 19 + Tailwind 4 + shadcn/ui, router + guards, RTK Query base API, login/register pages, `AppLayout`, dashboard placeholder, settings (theme), 404.
2. **Chats + documents**: chats CRUD + sidebar; Supabase signed upload → complete → Docling → chunks → Qwen3 embeddings → pgvector; status polling; view-url; delete.
3. **Ask**: hybrid search + RRF + reranker, Groq streaming over SSE, citations + sources panel, web search toggle, model picker, auto title, stop.
4. **Dashboard + finish**: dashboard endpoint + page, Ctrl+K palette, `scripts/eval_retrieval.py` with a question set, README rewrite.

## Known issues / notes

- The README still describes the old app; rewritten in Slice 4.
- The uncommitted change in `frontend/src/services/api.ts` (removes the web search flag and title event) belongs to the old frontend, which Slice 1 deletes; nothing to keep from it.
- Groq free-tier limits are changing (reports of ~100 requests per day per model from 2026-12-14). Check the Limits page in the Groq console before Slice 3.
