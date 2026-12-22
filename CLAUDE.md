# DocuMind AI

DocuMind AI is a document chat app: a user creates chats, uploads PDF, Word, Markdown or text files into a chat, and asks questions. Answers stream in and cite the exact document, page or section, and passage, and the user can open the original file. Retrieval is hybrid (vector + keyword) with reranking.

## Stack

- Backend: Python 3.12, uv, FastAPI (async), SQLAlchemy 2.0 async + asyncpg, Alembic, pydantic-settings
- Database: PostgreSQL 18 + pgvector (5 tables: users, chats, documents, document_chunks, messages)
- Auth: single JWT access token in localStorage (PyJWT), Argon2id passwords (pwdlib), no refresh token (D-004)
- RAG: Docling (OCR off) + HybridChunker, bge-base-en-v1.5 embeddings (local, D-022), hybrid search + RRF,ms-marco-MiniLM-L6-v2, Groq via LangChain, ddgs web search. Local models run on the GPU when there is one, otherwise the CPU (D-023)
- File storage: Supabase Storage, private bucket, signed upload/view URLs (D-006)
- Frontend: React 19 + TypeScript + Vite, react-router, Redux Toolkit + RTK Query (through one axios instance), Tailwind CSS 4 + shadcn/ui, react-hook-form (built-in rules), sonner, react-markdown. Same patterns as FreelanceHub (D-019)
- Tests: pytest + httpx (backend; LLM, embeddings and storage mocked)
- Lint/format: ruff (backend), oxlint + Prettier (frontend)
- Hosting: Oracle Cloud Always Free VM, CPU only (D-015); set up in Slice 4

## Commands

Run backend and frontend in two terminals. (Available from Slice 1.)

- Install: `cd backend && uv sync` and `cd frontend && npm install`. On Windows, `uv sync` installs the CUDA build of PyTorch (~2.5 GB more); Linux gets the CPU build (D-023). Stop the backend first: Windows locks torch's files while it runs.
- Run dev: `cd backend && uv run fastapi dev app/main.py` (API on http://localhost:8000, docs at /docs) and `cd frontend && npm run dev` (app on http://localhost:5173)
- The backend loads the embedding model at startup: the first start downloads it (~440 MB, plus Docling's models on the first PDF); later starts take ~15 s.
- Test: `cd backend && uv run pytest`
- Lint/format: `uv run ruff check .` and `uv run ruff format .` (backend), `npm run lint` and `npm run format` (frontend)
- Migrations: `uv run alembic revision --autogenerate -m "<name>"`, then `uv run alembic upgrade head`
- Test user: `uv run python scripts/seed.py` → `user1@mail.com` / `Pass@123`
- Database: local PostgreSQL 18 + pgvector, database `documindAI`. Tests use the same database; every test is rolled back (D-017).

## Folder structure

Backend (`backend/app`), organised by feature (D-005):

- `main.py` builds the app (CORS, error handlers, routers, loads models at startup).
- `core/`: `config.py` (settings from `.env`), `database.py` (async engine, `get_db`, `Base`), `errors.py` (`AppError` + handlers), `storage.py` (Supabase).
- Per feature (`auth/`, `chats/`, `documents/`, `dashboard/`): `router.py` → `service.py` → `models.py`, plus `schemas.py` (pydantic). `auth/service.py` hashes passwords and signs JWTs; `auth/dependencies.py` has `get_current_user`. `documents/ingest.py` is the indexing pipeline.
- `rag/`: the AI engine, no routes or tables (D-021). `embeddings.py`, `retriever.py` (hybrid search + rerank), `generator.py` (Groq prompt + stream + title), `web_search.py`.
- `alembic/` migrations, `tests/test_<feature>.py`, `scripts/` (seed, eval).

Frontend (`frontend/src`), organised by feature:

- `app/`: `store.ts` (store + typed hooks + login/logout listener), `api.ts` (`baseApi` with `axiosBaseQuery`; 401 → logout), `router.tsx` (routes + `ProtectedRoute` / `GuestRoute`).
- `lib/`: `axios.ts` (the one axios instance, token helpers, `toApiError`), `utils.ts` (`cn`).
- The browser calls the API's full address (`VITE_API_BASE_URL`, default `http://localhost:8000/api`); the backend's CORS allows only `FRONTEND_URL`. No Vite proxy.
- `features/<feature>/`: `<feature>Api.ts` (endpoints + types), `<feature>Slice.ts` if needed, its pages and components.
- `components/`: app-wide pieces (`AppLayout.tsx` with the collapsible sidebar, `shared.tsx` with `Logo` and `ThemeToggle`, `CommandPalette.tsx`). `components/ui/`: shadcn (add with `npx shadcn@latest add <name>`).
- `styles/index.css`: Tailwind + theme colours.

Keep it simple:

- One file per feature per layer. No tiny helper files or one-line functions: keep a step inside the main function that uses it, and extract only when several places need it (D-018).
- Every file starts with a short comment saying what it holds. Comments explain _why_, not what the code obviously does.
- Routers hold no logic. Services never touch `Request`/`Response`. Never run CPU-heavy work directly in `async def` (use a thread).
- Errors: raise `AppError(status, detail)`; the frontend shows `detail` in a toast, field errors under the input (D-014).

Naming:

- Python: `snake_case` files and functions, `PascalCase` classes. Functions are verbs: `create_chat`, `index_document`, `search_chunks`.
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

Update docs/handover.md. Add new decisions to docs/decisions.md.
