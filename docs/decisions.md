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

## D-009: Embeddings — Qwen3-Embedding-0.6B, local (2026-12-18) — replaced by D-022

- Options: A) all-MiniLM-L6-v2 (old, 384 dims, 256-token limit, English) / B) Qwen3-Embedding-0.6B local / C) Gemini embedding API (free tier limits, free-tier data may be used by Google)
- Chosen: **B**. 1024 dimensions, run with sentence-transformers through LangChain's HuggingFace embeddings. Questions use Qwen's query instruction; chunks are embedded without it. Loaded once at startup.
- Why: Much better retrieval than MiniLM, many languages, free, no rate limits, files never leave our server.
- Tradeoff I accept: About 1.5 GB RAM and slower indexing than MiniLM. The column is `vector(1024)`, so changing the model later means re-embedding everything.
- Revisit if: Hosting RAM is too small → a hosted embeddings API.

## D-010: Retrieval — hybrid search + RRF + a small reranker (2026-12-18)

- Problem: Pure vector search misses exact words (names, codes, numbers); keyword search misses synonyms.
- Chosen: Top 20 by vector similarity (pgvector cosine, HNSW) + top 20 by Postgres full-text (`simple` config, works for any language) → merged with Reciprocal Rank Fusion (`1 / (60 + rank)`) → reranked by a cross-encoder → best **6** to the LLM.
- Reranker: **`BAAI/bge-reranker-base`** (small and fast on CPU), name set in config. Harshal wants fast answers, so the bigger Qwen3 reranker is not the default; switch only if the eval (Slice 4) shows it is worth the extra time.
- Not in v1: rewriting follow-up questions before search (adds a Groq call and time); try it with the eval later.
- Revisit if: The eval shows weak retrieval.

## D-011: Answer model and web search — Groq, chosen per request (2026-12-18)

- Chosen: Groq through LangChain's `ChatGroq`, streaming. Allowed models are a list in server config; the default is `openai/gpt-oss-120b`. The frontend sends `model` and `web_search` with each question (both remembered in the browser, nothing stored per user). Web search (ddgs, 3 results) is **off by default**. Titles use the smallest allowed model.
- Why: Free credits; settings that belong to one question go with that question.
- Tradeoff I accept: Groq free-tier limits (requests per day per model, changing over time) → a 429 is shown as "The AI service is busy, try again in a minute".

## D-012: LangChain — used, but not for the SQL (2026-12-18)

- Chosen: LangChain for the Groq chat model, prompts, streaming and embeddings wrapper. Hybrid search is one SQL query we write ourselves (if `langchain-postgres` doesn't support RRF hybrid search, checked in Slice 3), exposed as a function the generator calls.
- Why: Standard building blocks, while the retrieval logic stays visible and explainable.

## D-013: Frontend stack (2026-12-18)

- Chosen: React 19 + TypeScript + Vite, react-router (URLs for every page), Redux Toolkit + **RTK Query** (same as FreelanceHub), Tailwind CSS 4 + shadcn/ui, react-hook-form + zod, sonner toasts, react-markdown (no raw HTML). The answer stream uses `fetch` + a small SSE reader in `lib/http.ts` (EventSource can't send the Bearer header). Organised by feature (spec §13).
- Why: Replaces the 430-line context and hand-written fetch layer with standard, cached server state and real routes.

## D-014: Error contract and status codes (2026-12-18)

- Chosen: Every error is `{"detail": "..."}` (+ `"fields"` for validation). Codes as in spec §8: 400 rule, 401 auth, 404 missing or not yours, 409 conflict, 413 too large, 415 unsupported type, 422 validation, 429 AI rate limit, 502 provider failure, 500 unexpected (generic message, details in logs). The frontend turns every error into a toast with `detail`; field errors go under inputs.

## D-015: Hosting — Oracle Cloud Always Free, CPU only (2026-12-18, decided 2026-12-20)

- Problem: the local models need ~1 GB RAM at startup and ~1.6 GB peak while Docling converts a 53-page PDF (measured); the reranker adds more. Free web hosts give 512 MB (Render, Koyeb) or less, and no free host offers an always-on GPU.
- Options: A) Oracle Always Free VM (ARM, ~2 OCPU / 12 GB RAM, $0, card for sign-up) / B) Hugging Face Spaces CPU (16 GB, but free access for new accounts unclear in 2026) / C) replace local models with APIs to fit 512 MB / D) API on a CPU host + GPU indexing worker on Modal (needs a card and a verification fee).
- Chosen: **A**, the whole app on the CPU. Only indexing is slow (~3 min for 53 pages, in the background); questions take a few seconds. For demos, `seed.py` adds a sample chat with documents already indexed.
- Tradeoff I accept: we run and update the server ourselves (Linux, HTTPS, Postgres); idle free VMs can be reclaimed; torch + Docling on ARM must be checked first (Slice 4). If uploads must be fast later, D is a clean add-on because indexing is one isolated function.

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

## D-020: Public landing page at `/`, dashboard at `/dashboard`, collapsible sidebar (2026-12-18)

- Problem: opening the app showed the login page straight away; there was no page that explains the product. On desktop the sidebar always took 256 px.
- Chosen:
  - `/` is a public landing page (hero with a product preview, how it works, features, retrieval pipeline, FAQ). Logged-in visitors see "Go to dashboard" instead of "Log in" / "Get started".
  - The dashboard moves to `/dashboard`; login and register send the user there.
  - The desktop sidebar collapses to icons with a lucide panel button; the choice is saved in localStorage (`documind.sidebarCollapsed`). Small screens keep the top bar.
  - `Logo` and `ThemeToggle` live in `components/shared.tsx` because the landing page, auth pages and the sidebar all use them. The theme switch moved from the user menu to its own button.
- Tradeoff I accept: the landing page is static marketing text that must be kept in step with the real features.

## D-021: Slice 2 implementation choices (2026-12-18)

- **Supabase:** the official `supabase` Python client (async). Its storage client pins `httpx<0.29`, so the dev pin moved to `httpx>=0.28.1` (test client only). Works with the new `sb_secret_` keys (checked live).
- **Embeddings:** sentence-transformers directly instead of LangChain's wrapper (updates D-012): one less layer, and the Slice 3 reranker uses the same library. Qwen3 is loaded in **float32**: measured 2.3x faster than bfloat16 on our CPU (32 chunks: 45 s vs 107 s).
- **PyTorch:** the CPU-only build from PyTorch's own index (`[tool.uv.sources]`), several GB smaller than the default GPU build. (Updated by D-023: CUDA build on Windows.)
- **Chunking:** Docling HybridChunker with Qwen's tokenizer, `max_tokens=400` (question + chunk must fit the reranker's 512 tokens), `merge_peers=True`, no overlap; the heading path is embedded with the text (`contextualize`). `.txt` goes through Docling's Markdown reader.
- **Indexing:** one document at a time (a lock around Docling + embedding) so two uploads don't fight for the CPU.
- **Structure:** `rag/` is a shared engine (embeddings now; retriever, generator, web search in Slice 3) with no routes or tables. `ingest.py` stays in `documents/` because it writes the documents tables. `documents.service` may call `chats.service.get_chat` (one ownership rule); `chats` never imports `documents.service`.
- **UI:** delete confirmations use shadcn `alert-dialog`. The chat list is `features/chats/ChatList.tsx` (used by `AppLayout`); the upload button lives inside `DocumentsPanel.tsx`.
- Tradeoff I accept: Qwen on CPU embeds ~1.4 s per chunk on this laptop, so a 20-page PDF takes about 1.5 minutes to become ready (the app stays usable meanwhile).

## D-022: Embeddings — bge-base-en-v1.5; 200-page limit (2026-12-19)

- Problem: Qwen3-Embedding-0.6B took ~1.4 s per chunk on our CPU, so a 200-page PDF (~400 chunks) would need ~11 minutes of embedding.
- Measured on our CPU (32 chunks; sanity check = 8 questions over 12 passages):

  | Model | Per chunk | Load (cached) | Vector | Languages | Sanity |
  |---|---|---|---|---|---|
  | Qwen3-Embedding-0.6B | 1420 ms | ~8 s | 1024 | 100+ | – |
  | **bge-base-en-v1.5** | 138 ms | 0.5 s | 768 | English | 8/8 |
  | bge-small-en-v1.5 | 65 ms | 0.8 s | 384 | English | 8/8 |
  | multilingual-e5-small | 79 ms | 3.8 s | 384 | ~100 | 6/8 |
  | granite-embedding-small-english-r2 | 346 ms | – | 384 | English | 8/8 |

- Chosen (replaces D-009 and the float32 note in D-021): **bge-base-en-v1.5**, 10x faster than Qwen, trained for retrieval, 512-token input (our chunks are ≤ 400). Matches the reranker (bge-reranker-base, English/Chinese). The reranker and keyword search make up most of the quality gap to Qwen. Migration `b7d2e5f8a913` changes the column to `vector(768)`.
- Limits: **200 pages** per PDF (Docling checks before parsing) and **800 chunks** per document for every type, because Word/Markdown/text have no pages. A 21-page test PDF gave 40 chunks, so 200 pages ≈ 400 chunks.
- Kept Docling for PDFs (Harshal's choice) over a fast text reader (pypdfium2, ~1 min for 200 pages): headings and tables in citations matter more than speed. Measured Docling at ~1.5–1.8 s per page on CPU (threads and the lighter egret layout model barely helped), so a 200-page PDF takes ~6 minutes to be ready, in the background.
- Tradeoff I accept: English-first retrieval (other languages work worse). Revisit if users need other languages → multilingual model (e.g. EmbeddingGemma or back to Qwen3) + multilingual reranker.

## D-023: GPU on the development laptop, CPU on the server (2026-12-20)

- Problem: indexing a 53-page PDF took ~3 minutes on the laptop CPU. Docling is ~92% of that time; embeddings ~7%.
- Measured on the 53-page lecture PDF (Docling's own stage timings; GTX 1650, 4 GB):

  | Setup | Docling | Embeddings | Total | Chunks |
  |---|---|---|---|---|
  | Docling + bge-base, CPU | 159 s (layout model 158 s, tables 64 s, overlapping) | 12.6 s | ~172 s | 76 |
  | **Docling + bge-base, GPU** | 37 s | 4.9 s | **~42 s** | 76 |
  | Docling native mode (no models), CPU | 1.8 s | 7.3 s | ~9 s | 17 |
  | Old setup: pypdf + 800/150 splitter + MiniLM, CPU | 0.5 s | 1.6 s | ~2 s | 58 |

  GPU memory used: 1.3 GB. Docling's native mode finds no headings, tables or reading order, so its 17 chunks span up to 6 pages each (citations like "pages 11–16"): rejected, like pypdf in D-022.
- Chosen: one codebase that uses the GPU when there is one. `pyproject.toml` takes PyTorch's CUDA build on Windows (the laptop) and the CPU build on Linux (the server, D-015) and macOS (which still gets Apple's GPU through MPS), using uv platform markers. Docling's device is `auto` by default; sentence-transformers is no longer forced to the CPU. The startup log shows the device.
- Tradeoff I accept: Windows installs ~2.5 GB more, even on a machine without an NVIDIA GPU (it then runs on the CPU). A Linux server with a GPU would still get the CPU build; supporting it needs a uv extra (`uv sync --extra gpu`), added only if such a server is ever used.
