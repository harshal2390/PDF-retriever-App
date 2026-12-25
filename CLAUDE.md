# DocuMind AI

DocuMind AI is a document chat app. A user creates chats, uploads PDF, Word, Markdown or text files into a chat, and asks questions about them (optionally with web search). Every answer cites the exact document, page or section, and passage, and the user can open the original file. Retrieval is hybrid (vector + keyword search) with reranking, and the answer comes from an LLM.

This file holds only what rarely changes. Specific choices (models, settings, limits, cutoffs, sizes) live in `docs/decisions.md` (D-numbers) and `docs/spec.md`; the current state and next step are in `docs/handover.md`.

## Stack

- Backend: Python 3.12, uv, FastAPI (async), SQLAlchemy 2 async + asyncpg, Alembic, pydantic-settings
- Database: PostgreSQL 18 + pgvector
- Auth: single JWT access token in localStorage (PyJWT), Argon2id passwords (pwdlib), no refresh token
- RAG: our own light file reader (pdfplumber, python-docx) for parsing and chunking, embedding and reranker models on Cloudflare Workers AI (called with httpx), hybrid search written in SQL, Groq LLMs via LangChain, a web search API. No AI model runs on our server: it must stay small enough for a free host. Which models and settings: docs/decisions.md
- File storage: Supabase Storage, private bucket, signed upload/view URLs
- Frontend: React + TypeScript + Vite, react-router, Redux Toolkit + RTK Query (through one axios instance), Tailwind CSS + shadcn/ui, react-hook-form, sonner toasts, react-markdown. Same patterns as FreelanceHub
- Tests: pytest + httpx (backend; LLM, models, web search and storage mocked; the database is real and every test is rolled back)
- Lint/format: ruff (backend), oxlint + Prettier (frontend)
- Hosting: see docs/decisions.md and docs/handover.md

## Commands

Run backend and frontend in two separate terminals.

- Install: `cd backend && uv sync` and `cd frontend && npm install`. Stop the backend first on Windows: it locks the installed packages while it runs.
- Run dev: `cd backend && uv run fastapi dev app/main.py` (API on http://localhost:8000, docs at /docs) and `cd frontend && npm run dev` (app on http://localhost:5173). Indexing and questions need internet: the models run on Cloudflare and Groq.
- Test: `cd backend && uv run pytest`
- Lint/format: `uv run ruff check .` and `uv run ruff format .` (backend), `npm run lint`, `npm run format` and `npm run build` (frontend)
- Migrations: `uv run alembic revision --autogenerate -m "<name>"`, then `uv run alembic upgrade head`
- Test user and demo chat: `uv run python scripts/seed.py` → `user1@mail.com` / `Pass@123`
- Check search and answer quality: `uv run python scripts/eval_rag.py` (search only, no Groq calls) or `... --answers` (also judges answers with the LLM). Needs the demo chat from `seed.py`.
- Settings come from `backend/.env` (template: `backend/.env.example`). Local database: `documindAI`; tests use the same database.

## Folder structure

Backend (`backend/app`), organised by feature:

- `main.py` builds the app (CORS, error handlers, routers) and, at startup, marks documents whose indexing was interrupted as failed.
- `core/`: `config.py` (settings from `.env`), `database.py` (async engine, `get_db`, `Base`), `errors.py` (`AppError` + handlers), `storage.py` (Supabase).
- Per feature (`auth/`, `chats/`, `documents/`, `dashboard/`, ...): `router.py` → `service.py` → `models.py`, plus `schemas.py` (pydantic). `auth/dependencies.py` has `get_current_user`. `documents/ingest.py` is the indexing pipeline, `documents/reader.py` turns a file into chunks.
- `rag/`: the AI engine, no routes or tables: `embeddings.py` (calls Cloudflare), `retriever.py` (hybrid search + rerank), `generator.py` (prompt, answer, title), `web_search.py`.
- `alembic/` migrations, `tests/test_<feature>.py`, `scripts/` (seed, eval, demo documents).

Frontend (`frontend/src`), organised by feature:

- `app/`: `store.ts` (store + typed hooks), `api.ts` (RTK Query base API using axios; 401 → logout), `router.tsx` (routes + route guards).
- `lib/`: `axios.ts` (the one axios instance, token helpers, `toApiError`), `utils.ts` (`cn`).
- The browser calls the API's full address (`VITE_API_BASE_URL`); the backend's CORS allows only `FRONTEND_URL`. No Vite proxy.
- `features/<feature>/`: everything for one feature: `<feature>Api.ts` (endpoints + types), `<feature>Slice.ts` if needed, its pages and components.
- `components/`: app-wide pieces (`AppLayout.tsx`, `shared.tsx`, ...). `components/ui/`: shadcn components (generated: add with `npx shadcn@latest add <name>`).
- `styles/index.css`: Tailwind + theme colours.

Keep it simple:

- One file per feature per layer. No tiny helper files or one-line functions: keep a step inside the function that uses it, and extract only when several places need it.
- Every file starts with a short comment saying what it holds. Comments explain _why_, not what the code obviously does.
- Routers hold no logic. Services never touch `Request`/`Response`. Never run CPU-heavy work directly in `async def` (use a thread).
- Errors: raise `AppError(status, detail)`; the frontend shows `detail` in a toast, field errors under the input.

Naming:

- Python: `snake_case` files and functions, `PascalCase` classes. Functions are verbs that say what they do: `create_chat`, `index_document`, `find_relevant_chunks`.
- Frontend: components and pages `PascalCase.tsx` with a default export; other files `camelCase.ts` (`chatsApi.ts`). Semicolons, single quotes (Prettier).

## Working rules

- I Harshal own all decisions. For architecture, libraries, database design, security: give 2-3 options with tradeoffs, lead with the recommended one, and wait for my choice. Check docs/decisions.md first; don't re-ask settled decisions.
- Plan first. List the files you will change and why. Wait for my "go" before editing.
- One small task at a time. Don't touch files outside the task.
- Never mix refactor, bug fix and new feature in one change.
- Don't add a new library without asking.
- After each change: what changed, why, how to test it.
- Use simple English. Explain any new concept in 3-4 lines.
- If unsure, say so. Don't guess or invent APIs.

## Session start

Read docs/handover.md, docs/decisions.md, docs/spec.md. Tell me in 5 lines where we are.

## Session end

Update docs/handover.md. Add new decisions to docs/decisions.md. This file changes only when the stack, commands, folder layout or rules change.
