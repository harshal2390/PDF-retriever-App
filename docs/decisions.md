# Decisions

Format: problem, options, chosen, why, tradeoff, revisit if. Newest at the bottom.

## D-001: Product scope — documents belong to a chat (2026-12-18)

- Problem: The old app had a shared document library plus a per-chat selection (a JSON list of ids), which made the data model and UI complicated, and retrieval was broken (vectors lived in the uploading chat's FAISS index only).
- Options: A) shared library + chat↔document join table / B) each document belongs to one chat (NotebookLM style)
- Chosen: **B**. No library page, no archive. The dashboard stays (`GET /api/dashboard`).
- Why: One foreign key (`documents.chat_id`) replaces the library, the selection and the join table. Fewer tables, endpoints and screens.
- Tradeoff I accept: Using the same file in two chats means uploading it twice.
- Revisit if: Users often need the same files across chats.

## D-002: Backend stack — FastAPI async, SQLAlchemy 2 async, Alembic, uv (2026-12-18)

- Problem: The old backend mixed sync DB helpers returning dicts, created tables at import, and had no migrations.
- Options (DB access): A) sync SQLAlchemy (FastAPI runs `def` routes in a thread pool) / B) async SQLAlchemy + asyncpg
- Chosen: **B, async**. Python 3.12, FastAPI, SQLAlchemy 2.0 async + asyncpg, Alembic migrations, pydantic-settings, uv + `pyproject.toml`, ruff, pytest.
- Why: The app mostly waits on the network (Groq streams for seconds, Supabase, DB). Async serves many waiting requests with one thread; streaming answers fit naturally.
- Tradeoff I accept: Every DB call needs `await`; no lazy loading of relations (load them explicitly). CPU-heavy work (Docling, embeddings) must run in a thread (`run_in_threadpool`), never directly in `async def`.
- Revisit if: Never for v1.

## D-003: Database — PostgreSQL + pgvector, 5 tables (2026-12-18)

- Problem: SQLite + FAISS files on disk; vectors separate from the data they belong to.
- Options: A) Postgres + pgvector / B) Postgres + FAISS files / C) a separate vector DB
- Chosen: **A**. Tables: `users`, `chats`, `documents`, `document_chunks`, `messages` (spec §6). All created in the first migration.
- Why: One database: chunks, vectors and keyword index sit next to the rows they belong to; deleting a document cascades to its chunks; hybrid search is one SQL query.
- Tradeoff I accept: pgvector must be installed into the local PostgreSQL (on Windows it is built from source, see handover).
- Revisit if: Millions of chunks (not expected).

## D-004: Auth — single JWT in localStorage, no sessions table (2026-12-18)

- Problem: The old app stored plain session tokens forever and hashed passwords with SHA-256 + a fixed salt.
- Options: A) JWT access token in localStorage / B) server-side sessions in an httpOnly cookie / C) JWT + refresh token
- Chosen: **A** (Harshal's choice). HS256, payload `sub` (user id) + `exp` (1 day). Sent as `Authorization: Bearer`. Passwords hashed with **Argon2id** (pwdlib). `get_current_user` loads the user from the DB on every request. Logout only deletes the token in the browser; any 401 logs the frontend out.
- Why: Simplest standard auth; no table, no cookie/CORS-credentials setup.
- Tradeoff I accept: A token stolen by XSS works until it expires; no server-side logout. So: short lifetime, never render raw HTML.
- Revisit if: "Log out of all devices" is needed → option C.

## D-005: Backend structure — feature folders (2026-12-18)

- Options: A) layer folders (`routers/`, `services/`, `schemas/`) / B) feature folders (`auth/`, `chats/`, `documents/`, each with `router.py`, `schemas.py`, `service.py`, `models.py`)
- Chosen: **B**, plus `core/` (config, database, security, errors, storage) and `rag/` (embeddings, retriever, generator, web search). See spec §12.
- Why: Common FastAPI layout; everything for one feature is in one folder.
- Rule: router = HTTP only; service = logic + DB; services never touch `Request`/`Response`.

## D-006: File storage — Supabase Storage, private bucket, signed URLs (2026-12-18)

- Problem: Users must be able to open the original file, and files are private.
- Options: A) Cloudinary signed upload (public delivery links; free plan blocks PDF delivery by default) / B) AWS S3 presigned URLs / C) Supabase Storage signed upload URL
- Chosen: **C**. Private bucket; the backend creates a signed upload URL for one exact path; the browser uploads directly; viewing uses a signed URL valid for 5 minutes. Path: `{user_id}/{chat_id}/{document_id}.{ext}`.
- Why: Same pattern as S3 presigned URLs, private by default, free plan (50 MB per file, 1 GB total).
- Tradeoff I accept: One more service and key; free-plan storage cap.
- Revisit if: Storage grows past the free plan.

## D-007: Upload and indexing — simple flow with FastAPI BackgroundTasks (2026-12-18)

- Problem: Indexing (parse + embed) takes seconds to minutes and must not block the request.
- Options: A) FastAPI `BackgroundTasks` in the API process / B) Postgres-as-queue + separate worker / C) ARQ or Celery + Redis
- Chosen: **A** (Harshal's choice). Flow: create row + signed URL → browser uploads → `POST /documents/{id}/complete` → backend checks the real file in storage → `202` → background task indexes → `ready`/`failed`. The frontend polls `GET /chats/{id}`.
- Safety nets: the real file is checked before indexing; indexing replaces old chunks (safe to re-run); at startup, documents stuck in `processing` are set to `failed` ("Processing was interrupted, please upload again").
- Why: No extra process or service; easy to explain end to end.
- Tradeoff I accept: Work in progress is lost if the server restarts; heavy indexing shares the CPU with the API.
- Revisit if: Many users upload at once, or before running more than one server → option B.

## D-008: Parsing — Docling, OCR off; PDF, DOCX, MD, TXT (2026-12-18)

- Options: A) Docling / B) light per-format parsers (pypdf, python-docx) / C) MarkItDown
- Chosen: **A, with OCR turned off.** File types: PDF, DOCX, Markdown, plain text. Images and scanned PDFs are out of scope (they fail with a clear reason).
- Why: One library for all formats; keeps headings, lists and tables; its HybridChunker splits by document structure and keeps page numbers and headings for citations.
- Tradeoff I accept: Larger install (it uses torch) and slower than plain text extraction; OCR off keeps it reasonable.
- Revisit if: OCR or images come into scope.

## D-009: Embeddings — Qwen3-Embedding-0.6B, local (2026-12-18)

- Options: A) all-MiniLM-L6-v2 (old, 384 dims, 256-token limit, English) / B) Qwen3-Embedding-0.6B local / C) Gemini embedding API (free tier limits, free-tier data may be used by Google)
- Chosen: **B**. 1024 dimensions, run with sentence-transformers through LangChain's HuggingFace embeddings. Questions use Qwen's query instruction; chunks are embedded without it. Loaded once at startup.
- Why: Much better retrieval than MiniLM, many languages, free, no rate limits, files never leave our server.
- Tradeoff I accept: About 1.5 GB RAM and slower indexing than MiniLM. The column is `vector(1024)`, so changing the model later means re-embedding everything.
- Revisit if: Hosting RAM is too small → a hosted embeddings API.

## D-010: Retrieval — hybrid search + RRF + a small reranker (2026-12-18)

- Problem: Pure vector search misses exact words (names, codes, numbers); keyword search misses synonyms.
- Chosen: Top 20 by vector similarity (pgvector cosine, HNSW) + top 20 by Postgres full-text (`simple` config, works for any language) → merged with Reciprocal Rank Fusion (`1 / (60 + rank)`) → reranked by a cross-encoder → best **6** to the LLM.
- Reranker: **`BAAI/bge-reranker-base`** (small and fast on CPU), name set in config. Harshal wants fast answers, so the bigger Qwen3 reranker is not the default; switch only if the eval (Slice 5) shows it is worth the extra time.
- Not in v1: rewriting follow-up questions before search (adds a Groq call and time); try it with the eval later.
- Revisit if: The eval shows weak retrieval.

## D-011: Answer model and web search — Groq, chosen per request (2026-12-18)

- Chosen: Groq through LangChain's `ChatGroq`, streaming. Allowed models are a list in server config; the default is `openai/gpt-oss-120b`. The frontend sends `model` and `web_search` with each question (both remembered in the browser, nothing stored per user). Web search (ddgs, 3 results) is **off by default**. Titles use the smallest allowed model.
- Why: Free credits; settings that belong to one question go with that question.
- Tradeoff I accept: Groq free-tier limits (requests per day per model, changing over time) → a 429 is shown as "The AI service is busy, try again in a minute".

## D-012: LangChain — used, but not for the SQL (2026-12-18)

- Chosen: LangChain for the Groq chat model, prompts, streaming and embeddings wrapper. Hybrid search is one SQL query we write ourselves (if `langchain-postgres` doesn't support RRF hybrid search, checked in Slice 4), exposed as a function the generator calls.
- Why: Standard building blocks, while the retrieval logic stays visible and explainable.

## D-013: Frontend stack (2026-12-18)

- Chosen: React 19 + TypeScript + Vite, react-router (URLs for every page), Redux Toolkit + **RTK Query** (same as FreelanceHub), Tailwind CSS 4 + shadcn/ui, react-hook-form + zod, sonner toasts, react-markdown (no raw HTML). The answer stream uses `fetch` + a small SSE reader in `lib/http.ts` (EventSource can't send the Bearer header). Organised by feature (spec §13).
- Why: Replaces the 430-line context and hand-written fetch layer with standard, cached server state and real routes.

## D-014: Error contract and status codes (2026-12-18)

- Chosen: Every error is `{"detail": "..."}` (+ `"fields"` for validation). Codes as in spec §8: 400 rule, 401 auth, 404 missing or not yours, 409 conflict, 413 too large, 415 unsupported type, 422 validation, 429 AI rate limit, 502 provider failure, 500 unexpected (generic message, details in logs). The frontend turns every error into a toast with `detail`; field errors go under inputs.

## D-015: Hosting — decided later (2026-12-18)

- Note: D-009 (local models, ~1.5 GB RAM for embeddings + reranker + Docling) will drive the hosting choice.

## D-016: Rebuild inside this repo, start with an empty database (2026-12-18)

- Options: A) new repo / B) rebuild in this repo
- Chosen: **B**. The old `app/` and the old frontend `src/` are replaced slice by slice; git history keeps them as reference. The RAG prompt ideas, web search and the UI look are carried over. Old SQLite data is not migrated.

## D-017: One database for development and tests; tests roll back (2026-12-18)

- Problem: Tests need a real Postgres (pgvector, full-text), and Harshal wants a single database.
- Options: A) a separate test database / B) the same database, each test inside a transaction that is rolled back
- Chosen: **B** (Harshal's choice). Database `documindAI`. Every test opens a connection, starts a transaction, gives the app a session bound to it, and rolls back at the end, so no test data stays and dev data is never changed.
- Tradeoff I accept: Tests need the migrations applied first (`alembic upgrade head`); a test that commits outside the shared connection would leak data (the fixture prevents that).
- Seed user: `user1@mail.com` / `Pass@123`.

## D-018: Code style — readable files, no tiny helpers (2026-12-18)

- Every file starts with a short comment on what it holds; comments explain *why*.
- File and function names say what they do (`register_user`, `get_current_user`, `index_document`).
- No tiny helper files or one-line functions: a step stays inside the main function that uses it unless several places need it.

## D-019: Frontend follows FreelanceHub's patterns; axios + CORS, no proxy (2026-12-18)

- Problem: Harshal wants the same simple, familiar frontend syntax as FreelanceHub.
- Chosen (updates D-013):
  - One axios instance in `lib/axios.ts` (token interceptor, `toApiError`); RTK Query sends requests through it with `axiosBaseQuery`.
  - The auth slice holds only the token; the user comes from `useGetMeQuery`. A listener in `store.ts` saves/clears the token in localStorage and clears the cache on logout.
  - Endpoints are plain `build.mutation` / `build.query`; the page dispatches `loggedIn` after `unwrap()`.
  - Forms use react-hook-form's built-in rules (no zod). Pages are default exports. Prettier: semicolons, single quotes.
  - No Vite proxy: the browser calls `VITE_API_BASE_URL` (default `http://localhost:8000/api`) and FastAPI's CORS allows only `FRONTEND_URL`. Dev works the same way as a deployed frontend and backend on two addresses.
- Tradeoff I accept: CORS must list every frontend address (dev and live).
