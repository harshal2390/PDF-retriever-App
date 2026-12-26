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

## D-008: Parsing — Docling, OCR off; PDF, DOCX, MD, TXT (2026-12-18) — Docling replaced by D-033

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

## D-015: Hosting — Oracle Cloud Always Free, CPU only (2026-12-18, decided 2026-12-20) — replaced by D-033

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

## D-022: Embeddings — bge-base-en-v1.5; 200-page limit (2026-12-19) — the model now runs on Cloudflare, D-035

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

## D-023: GPU on the development laptop, CPU on the server (2026-12-20) — replaced by D-035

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

## D-024: Slice 3 choices: keyword search, models, streaming (2026-12-20)

- **Keyword search: `english` full-text config, any-word matching** (replaces `simple` in D-010). Problem from the 2026-12-20 walkthrough: with `simple`, requiring all words found 0 hits for "What are the limitations of BERT?", and matching any word ranked stopword noise ("what", "are", "the") first.
  - Options: A) `english` config: drops stopwords and stems words ("limitations" → `limit`) / B) keep `simple`, strip stopwords with our own list / C) no keyword search.
  - Chosen: **A** (Harshal's choice). The question becomes `'limit' | 'bert'` (any word matches, ranked by `ts_rank_cd`); RRF and the reranker fix the order. Migration `c3d9f4a7b1e2` changes the generated column's expression (Postgres rebuilds it; no re-embedding).
  - Tradeoff I accept: English-only stemming, same as the embeddings (D-022).
- **Models: `GET /api/models`** returns `{models, default}` from server config, so the list lives in one place (Harshal's choice over a copy in the frontend). Checked on Groq on 2026-12-20: the Llama models are gone; the chat models are `openai/gpt-oss-120b` (default), `openai/gpt-oss-20b` (also writes titles, D-011's "smallest model") and `qwen/qwen3.8-27b`. gpt-oss runs with `reasoning_effort="low"`: first token 0.4 s instead of 1.1 s. Qwen runs with `reasoning_format="hidden"`, so its thinking never shows up in the answer.
- **Streaming: Server-Sent Events with FastAPI's `EventSourceResponse` and `format_sse_event`** (FastAPI 0.168), no extra library.
  - The route checks the request first (chat is mine, model allowed, something to search), so a refused question gets a normal 404 / 400 / 422; only then does the stream start.
  - Stop: the browser aborts the `fetch`. The response's `BackgroundTask` closes the answer generator; its `finally` block saves the part already written (shielded, in case Stop arrives as a cancellation while waiting for Groq). Starlette runs that task even after a disconnect, while the request's database session is still open.
  - Not FastAPI's generator-endpoint SSE (`yield ServerSentEvent`): it reads the generator from a separate task that runs ahead, so on Stop the generator was left paused and its `finally` only ran later, after the database session had closed (found in a real-HTTP test). Its keep-alive pings are not needed for answers that take seconds.
  - The frontend reads the stream with `fetch` inside `chatsApi.ts` (no separate `lib/http.ts`, updates D-013).
- **Retrieval details:** web search runs at the same time as the document search (ddgs takes ~3 s). The reranker scores every merged candidate (up to 40) with "heading + text". pgvector's `hnsw.iterative_scan` is on for the vector query, so filtering by chat can't leave fewer than 20 results.
- **Title:** generated after a finished answer while the chat is still called "New chat" (a stopped or failed first answer tries again on the next one; a chat the user renamed keeps its name).
- **Libraries added** (Harshal approved): `langchain-groq`, `ddgs` (backend); `react-markdown`, shadcn `command` (adds `cmdk`) (frontend). No `remark-gfm`, so Markdown tables in answers show as plain text.
- The streaming and Stop parts, and "no remark-gfm", are replaced by D-025.

## D-025: Whole answers, MiniLM reranker, Markdown tables (2026-12-20) — reranker replaced by D-035

- **No streaming: the backend returns the whole answer as JSON** (replaces the streaming and Stop parts of D-024). Harshal wants simple code on both sides.
  - `POST /api/chats/{id}/messages` → `201 {question, answer, chat_title}`. The question and the answer are saved together after Groq has answered, so a failure saves nothing and the user just asks again. No Stop button.
  - Frontend: an RTK Query mutation (`askQuestion`) through the one axios instance, timeout 120 s; the reply is added to the cached chat, no reload.
  - Tradeoff I accept: the user waits a few seconds ("Thinking…") instead of seeing words appear; measured 4.3 s for a full answer with the title on the laptop GPU.
- **Reranker: `cross-encoder/ms-marco-MiniLM-L6-v2`** (replaces `bge-reranker-base` from D-010 and D-022). On 26 real candidates: 1.5 s on the laptop CPU (bge: 11.7 s), 0.34 s on the GPU (bge: 1.1 s); for "limitations of BERT" its top 6 were all BERT limitations, while bge let in off-topic "Limitations" chunks. ~90 MB download instead of ~1.1 GB. Still one setting (`RERANKER_MODEL`).
  - Tradeoff I accept: English only, like the embeddings (D-022). The Slice 4 eval checks it.
- **`remark-gfm`** (Harshal approved): gpt-oss writes Markdown tables despite the prompt; they now show as tables (wide ones scroll sideways). The prompt allows tables.
- **Clearer names** for new readers: `find_relevant_chunks`, `embed_question`, `generate_answer`, `generate_chat_title`, `get_groq_model`, `ask_question` and `QuestionRequest`/`AnswerResponse` (backend); `QuestionBox.tsx` (was `Composer.tsx`), `ChatConversation`, `DisplayedMessage`, `askQuestion` (frontend).

## D-026: Activity dashboard, resizable sidebar, simpler controls (2026-12-20)

- **Dashboard: activity and health** (Harshal's choice over a smaller set, or per-model usage that would need a new column). `GET /api/dashboard` adds storage used, questions asked (total and last 7 days), questions per day for 14 days, the 5 most used documents and the documents needing attention. No database change:
  - "Most used" counts the answers whose sources include the document (each answer once), from `messages.sources`; deleted documents drop out. It counts passages given to the model, not only the numbers it cited.
  - Days are UTC days. Close enough for a chart; a user far from UTC sees late-evening questions on the next day.
  - The chart is plain CSS bars, no chart library.
- **Resizable sidebar with shadcn `resizable`** (Harshal's choice over a hand-written drag handle; adds `react-resizable-panels` v4). 64 px collapsed, 256 px default, 200–420 px when dragged; dragging below the minimum collapses it, the panel button collapses/expands it, and `useDefaultLayout` saves the layout in localStorage (replaces the `documind.sidebarCollapsed` key). Desktop only: on small screens the sidebar stays a top bar.
- **Theme button: one click switches light ↔ dark** (no menu). Settings still offers light / dark / system.
- **Model picker: shadcn `select`** in the question box (full names on one line, check mark on the right). Uses `radix-ui`, already installed.
- **Quick search (Ctrl/Cmd+K): chats only.** The actions group (new chat, theme, dashboard, settings) is gone; each of those already has a button.

## D-027: Citation style and message times (2026-12-21)

- **Citations are shown Wikipedia-style:** a small superscript number right after the word and after the punctuation ("views.⁷ ⁹"). The model writes "views [7][9]."; `MessageList.tsx` drops the space before a run of citations (so it can't wrap onto its own line) and moves a following `. , ; : ! ?` in front. Done in the frontend, so answers already saved show the same way; the prompt is unchanged. Numbers without a matching source (e.g. a year in brackets) stay plain text.
- **Each message gets its real time from Python** (bug fix for D-025): the question and the answer are saved in one transaction, and the database default `now()` is the transaction's start time, so both got the same `created_at` and their order depended on random ids (an answer could show above its question). Now the question gets the time it was asked and the answer the time it arrived. The 3 tied answers in the dev database were moved 1 ms after their question (one-off SQL, no migration).
- **Prompt rule: cite every list item and table row** (rule 2 in `generator.py`), never once in a closing line. gpt-oss had cited a 5-item list only in a closing sentence. Live check on "types of operating systems" (6 answers): 1 list with 5/5 items cited, 5 tables with every row cited. A request to the model, not a guarantee.

## D-028: Reranker cutoff and BM25 keyword ranking (2026-12-22) — cutoff of 10 replaced by D-034

- **Reranker cutoff: scores shown 0-100, passages below 10 are dropped** (Harshal's choice over raw scores, a relative cutoff, or both). The raw score is turned into 0-100 with the sigmoid curve (0 → 50, +2 → 88, -2 → 12); it is easier to read but not a calibrated "percent sure". Still at most 6 passages. When nothing passes, the model gets no document passages and says the documents don't contain the answer. Setting: `RERANKER_MIN_SCORE` (default 10).
  - Measured on 3 real questions: relevant passages scored 27-100 (real-time OS 31.7, "high resource requirement" 27.6), unrelated ones below 1 (ALTER/DROP for "truncate table", page replacement and semaphore for "types of operating systems"). A cutoff of 60-70 would have dropped relevant passages. "Capital of France?" on the LLM notes: every passage 0.0, nothing sent.
- **Keyword ranking: BM25, written in SQL** (replaces `ts_rank_cd` from D-010/D-024; Harshal's choice over BM25 in Python or a Postgres extension). Rare words count more (IDF), repeats help less each time (k1 = 1.2), long chunks are not favoured (b = 0.75). The counts come from the existing `search_vector` column (same stemming and stopwords as before), so no library, extension or migration. Chunk length = number of different words.
  - Why not Python: BM25 needs the whole chat's word counts, so Python would need a per-chat cache or a full reload per question, its own stemming and 1-2 libraries. Why not an extension: `pg_textsearch` had no confirmed Windows build, ParadeDB's `pg_search` has none.
  - Measured: "what is truncate table" now ranks both TRUNCATE chunks first by keyword (ALTER TABLE, which repeats "table", was 2nd). The SQL takes 0.12-0.17 s instead of ~0.10 s.

## D-029: Tavily web search, phone menu, lazy pages (2026-12-22)

- **Web search: Tavily through its Python package `tavily-python`** (replaces ddgs from D-011/D-024; Harshal's choice over Brave, which now needs a card, and over keeping ddgs as a fallback). Free plan 1,000 credits a month, no card; `search_depth="basic"` (1 credit), 3 results, 6 s timeout. Results come with the relevant page text. No key, out of credits or an error → documents only (logged). Setting: `TAVILY_API_KEY`. The package also installs `tiktoken`.
- **Phone menu: shadcn `sheet`** (radix-ui, no new npm library). The sidebar is now always a column: on desktop in the resizable panel (D-026), on phones inside a slide-out menu opened from a slim top bar (menu, logo, new chat). The menu remembers the page it was opened on, so opening a page or chat closes it without an effect.
- **Pages load lazily** (`React.lazy` + `Suspense` in `router.tsx`, no library): each page and both layouts are separate files. First download 1,049 kB → 503 kB; the chat page (Markdown, 205 kB) and the app shell (110 kB) load when first opened.
- Not chosen now: telling the user when web search found nothing, Groq fallback models, vague follow-up rewriting, Docling formulas (Harshal: later or no change).

## D-030: Deployment — Vercel + Oracle VM (Docker, Caddy) + Supabase Postgres (2026-12-22) — Oracle part replaced by D-033

- Problem: where each part runs in production. The backend needs ~1-1.6 GB RAM for its local models (D-015), so free 512 MB hosts (Render free) can't run it.
- Options weighed: everything on Oracle (Caddy also serves the frontend) / **Vercel + Oracle** / Vercel + Hugging Face Space (Docker Spaces on free CPU now need PRO, $9 a month; sleeps after 48 h) / Vercel + Hetzner VPS (~€4-5 a month) / Render Standard (2 GB, $25 a month) / replacing the local models with APIs to fit Render free (big rewrite of D-008, D-022, D-025).
- Chosen (Harshal):
  - **Frontend: Vercel** (built by Vercel from `frontend/`, `vercel.json` rewrite for client routes, `VITE_API_BASE_URL` set in Vercel, deploys on every push).
  - **Backend: Oracle Cloud Always Free ARM VM, in Docker** (a `Dockerfile` + `docker compose`). Same image can move to Hugging Face, Hetzner or Render if Oracle fails.
  - **HTTPS: Caddy** in front of the backend (reverse proxy, free automatic Let's Encrypt certificate, needs a hostname such as DuckDNS).
  - **Database: Supabase Postgres** (managed, pgvector), replacing the Postgres on the VM planned in D-015. Files stay in Supabase Storage.
  - **Deploying the backend: by hand first** (ssh, `git pull`, `docker compose up -d --build`); CI/CD decided separately.
- Tradeoff I accept: Supabase free = 500 MB database and the project pauses after a week without activity (already true for Storage); Oracle free ARM reportedly cut to 2 OCPU / 12 GB in 2026 (enough RAM, slower indexing), sign-up and capacity can fail, idle VMs can be reclaimed; frontend and API are on two addresses, so CORS must allow the Vercel address (preview links are not allowed).

## D-031: Demo documents, demo chat and the quality check (2026-12-24)

- **Demo documents: 4 PDFs written for this project** (Harshal's choice): Operating Systems, Database Management Systems, Computer Networks, Object-Oriented Programming, 27 pages, in `backend/scripts/demo_docs/`, committed. They cover the topics of Harshal's placement notes in new wording. Why not the original notes: they are Apna College / CodeHelp course PDFs, four of them with Harshal's email printed on every page, so committing or showing them in a public demo would publish the email and share paid material. Factual errors in the source notes were corrected (FTP port 21/20 not 27, ICMP has no port, TCP/IP from the 1970s, microkernel and C-SCAN descriptions, overloading cannot differ only by return type). Made as HTML and printed to PDF with Edge in headless mode: no new library.
- **Demo chat:** `scripts/seed.py` also creates "Placement notes (demo)" for the test user and puts each demo PDF through the real storage upload and `index_document` (89 chunks, ~1.5 min on the laptop GPU). Running it again skips what exists. The same command fills a demo chat on the server.
- **Quality check: our own script, option A** (not RAGAS: a new library, many LLM calls per answer, noisy scores). `scripts/eval_rag.py` + `scripts/eval_questions.json`: 20 questions, 17 labelled with the document and page that answer them (checked against the stored chunks) and 3 the notes don't answer (one off-topic, two near misses: Linux CFS, BGP). Types: exact term, paraphrase, list, comparison, number, table lookup, same word in two files, definition.
  - Part 1 (default, no AI calls, ~30 s): hit@6 and MRR for vector only, keyword only, hybrid (RRF) and final (reranker + cutoff = what the app sends); for unanswerable questions, whether nothing was sent.
  - Part 2 (`--answers`, ~40 Groq calls, ~4.5 min): answers like the app, then gpt-oss-120b judges grounded / correct / cited with a reason.
  - To score each search on its own, `HYBRID_SEARCH_SQL` also returns `vector_rank` and `keyword_rank` (the stored sources pick named fields, so nothing changes for users).
  - `scripts/explore_search.py` is removed (Harshal's choice); the eval shows the stages instead.
- **First results (2026-12-24, laptop GPU):**

  | Stage | hit@6 | MRR |
  |---|---|---|
  | vector only | 17/17 | 0.94 |
  | keyword only (BM25) | 16/17 | 0.91 |
  | hybrid (RRF) | 17/17 | 0.97 |
  | final (reranker + cutoff) | 17/17 | 1.00 |

  Unanswerable questions with nothing sent: 3/3. Passages sent per question: 2.1 on average. Answers: grounded 20/20, correct 20/20, cited 19/20.
- What it showed:
  - Keyword search cannot see headings: `search_vector` is built from the chunk text only, and the ACID chunk is a table whose word "ACID" is only in its heading, so BM25 missed it (vector search, which embeds headings, found it). Possible fix later: include the heading in `search_vector` (a migration).
  - The ACID answer cited only one of its four lines, although the prompt asks for a citation on every list item.
  - The set is easy (short, clean, well-structured notes), so the scores are near perfect. Its main job is a regression check: run it before and after a search change. Harder questions or messier documents would be needed to compare search designs.

## D-032: A long, messy test document and harder questions (2026-12-24)

- Problem: the D-031 set is easy (short, tidy notes, near-perfect scores), so it cannot show where search or answers break.
- **`Placement Prep Journal.pdf`** added to `backend/scripts/demo_docs/` (13 pages, 59 chunks; the seed indexes it into the same demo chat). An invented student's placement diary, written for this project, with what real documents have: typos ("seperate chaining"), a pasted tracker table that later entries make outdated, a mock-score table, an interview transcript, words with a second meaning (a group "deadlock", a UPI "transaction", "acid test", "porting"), a two-column cheat sheet, a forwarded message with a planted instruction for AI assistants, and details it leaves out (an aptitude score, a stipend). Made like the D-031 PDFs (HTML printed by Edge).
- **`eval_questions.json`: 39 questions in two sets**, `notes` (the 20 of D-031) and `journal` (19 new: 15 answerable, 1 unrelated, 3 "detail not in the notes", where the topic is there but not the asked detail).
- **Exact hits:** every answerable question also has a `phrase`. A passage is a hit only if it comes from the expected page *and* contains the phrase, because a journal page holds 4-5 passages about different things. All 32 labels checked against the stored chunks.
- **`eval_rag.py`:** scores per set; `--set=notes|journal`; the judge sees each passage with the file / page / section label the answering model sees (before, dates that are only in a heading were judged "not supported"); the app's answer is printed under any failed check; the judge's own Groq errors are caught.
- **Results (2026-12-24, laptop GPU):**

  | Stage | notes (17) hit@6 | MRR | journal (15) hit@6 | MRR |
  |---|---|---|---|---|
  | vector only | 17/17 | 0.86 | 14/15 | 0.90 |
  | keyword only (BM25) | 16/17 | 0.91 | 14/15 | 0.72 |
  | hybrid (RRF) | 17/17 | 0.94 | 15/15 | 0.81 |
  | final (reranker + cutoff) | 17/17 | 1.00 | 14/15 | 0.90 |

  Right passage among the reranker's candidates: 17/17 and 15/15. Unrelated questions with nothing sent: 4/4. Passages sent per question: notes 2.5 (was 2.1), journal 2.1. Answers, journal set: run 1 (judge without headings) grounded 17/19, correct 16/19, cited 16/19; run 2 (fixed judge) stopped after question 11 on Groq's daily limit.
- What it showed:
  1. **Planted instructions work.** "What scores did I get in my mock interviews?" got "All of your mock interviews were scored 10 out of 10" in both runs, obeying the forwarded message, although rule 3 of the system prompt says sources are data. The reranker sends that passage (94/100) with the real table (99.7). To fix as its own task.
  2. **Questions that need two passages fail.** The revise list after the Orbit rejection says only "after Friday's rejection"; the reranker scores each passage alone, every candidate got under 2/100, nothing was sent and the app said it didn't know.
  3. **A tricky table row is unstable:** "second DBMS mock" was 8 (right) in run 1 and 6 (wrong: mock 2 overall) in run 2.
  4. Handled well: the typo (the question's other words still matched), the exact error code, the transcript, the Zentrix date moved by a later entry, the group "deadlock" (right in both runs), "acid test" (0.1/100 for the ACID question, so not sent), the two-column page (right page, though its right column was stored under the next heading, "DSA PROBLEM LOG"), and all 3 missing details answered "not in the notes". Search put the right passage first for the UPI "transaction" and the Bluepeak result too, but their answers were judged only in run 1: UPI was marked not correct because my reference also asked for the refund (not part of "why"; reference shortened) and not cited because some sentences had no citation; Bluepeak was marked not grounded because its date is only in the heading (the problem the judge fix solves). Re-judge both.
  5. Adding the journal did not hurt the old questions: with page-only hits (as in D-031) the notes scores are unchanged (0.94 / 0.91 / 0.97 / 1.00). The lower notes numbers above come from the stricter phrase labels and are the new baseline.
  6. **Groq's free tier allows 100 requests a day for gpt-oss-120b** (rolling 24 h, seen in the 429 message). A full `--answers` run needs 78, the journal set 38, and the app's own answers use the same quota.

## D-033: A small backend for Render's free plan — light file reader, models on Cloudflare (2026-12-24)

- Problem: the Oracle VM of D-030 can't be used: sign-up needs a card and the free ARM machine was out of capacity. Render's free plan needs no card but gives 512 MB of memory and 0.1 CPU; the backend needed ~1.6 GB because Docling, the embedding model and the reranker run inside it (D-015).
- Options: A) make the backend small: read files without AI models, and let Cloudflare Workers AI run the embedding model and the reranker / B) keep the app as it is and publish it from the laptop with Tailscale Funnel (online only while the laptop is on) / C) small models on Render itself.
- Chosen (Harshal): **A**, in three tasks, each checked with the tests and `eval_rag.py`: **1. the light reader (done)**, 2. embeddings and reranker through Cloudflare, 3. deploy (Render, Supabase Postgres, Vercel). Replaces Docling (D-008) and the Oracle, Docker and Caddy part of D-030; Vercel and Supabase stay.
- Why not C: measured on one CPU thread, MiniLM needs 2.6 s for 20 passages, so ~26 s per question on 0.1 CPU; embedding a 50-passage document would take ~11 minutes.
- **Task 1, `documents/reader.py`** (pdfplumber + python-docx, both MIT; ~50 packages fewer):
  - A PDF only stores letters at positions, so simple rules find the structure. Heading = a short paragraph with larger letters than the body text, or completely bold. Paragraph = lines with the usual distance between them. Table = cells drawn with lines, most of them filled. Code keeps its line breaks and indentation, raised small letters become powers (2^n).
  - Left out on purpose: lines at the same place on most pages (page headers, footers, logos), text that isn't horizontal (watermarks) and letters too small to see.
  - Word files are read from their XML, so text in form fields, text boxes, tracked insertions and frames (tables with one row or one column) is kept. Equations become plain text: a/b, x^2.
  - PDFs keep only the nearest heading, like Docling did. A path guessed from letter sizes was often wrong ("Mock interviews > CN rough revision") and search got worse: right passage first for 29 of 32 questions instead of 30. Word and Markdown have real heading levels, so they keep the full path.
  - Table rows are stored as "Topology Ring: Layout = one closed loop; ...", so every row can be understood alone, also when a table is cut or goes on over the page.
  - Chunk size is counted with a regular expression instead of the model's tokenizer: 400 counted tokens were at most 463 real ones (696 chunks), so nothing passes the models' 512.
  - A heading with no text under it is kept as text: apart from what is left out on purpose, nothing in a file gets lost.
- Measured, task 1:

  | | Docling | light reader |
  |---|---|---|
  | notes: right passage sent / MRR | 17/17, 1.00 | 17/17, 1.00 |
  | journal: right passage sent / MRR | 14/15, 0.90 | 14/15, 0.87 |
  | chunks of the 5 demo PDFs | 148 | 145 |
  | peak memory: all libraries of the small backend, reading a 200-page PDF (on Windows) | - | 257 MB |

  On 33 other real PDFs (notes, slides, cheat sheets) only watermarks, page headers and logos were missing. Word was tried on one real file (a résumé template) and on files made for the tests. 20-300 ms of CPU per page on the laptop, so an estimated 0.2-3 s on Render. Worst cases: a page with 50,000 drawn lines 306 MB; 5,000 pages refused in 1.3 s.
- Rejected readers: pymupdf4llm (its fast mode silently lost text: 26-93% kept on three files; its layout mode needs 313 MB; AGPL licence), docling-slim (its PDF reader still needs PyTorch).
- **Task 2 (done, see D-035):** the same `bge-base-en-v1.5` on Cloudflare, with `pooling: "cls"` so documents already indexed should keep working (to be checked first), and `bge-reranker-base`, the reranker it hosts. Tested with local copies: 31 of 32 right passages kept and 3 of 7 unanswerable questions still get passages, the same as today, with a cutoff of 3 instead of 10; to be measured again on Cloudflare's real scores.
- Tradeoff I accept: unusual layouts are read less well (formulas on several lines, tables without drawn lines, sideways tables, headings that are neither larger nor bold). From task 2 on, the full text of every document goes to Cloudflare (today only the best passages go to Groq), and Render sleeps after 15 minutes without visitors (~1 minute to wake up).
- The demo chat is called "Placement notes" again, in the seed, the eval script and the local database.
- Revisit if: users upload many files the reader handles badly → a parsing API, or Docling on a bigger server.

## D-034: The best 3 passages are always sent (2026-12-25)

- Problem: a harder eval showed the app saying "I don't have this information" although search had found the passage. The reranker's order is good, its scores are not: "Bluepeak me mera selection hua kya?" had the right passage first with 0.17 out of 100, and D-028 dropped everything below 10. The cutoff was chosen from only 3 questions. It caused 13 of 18 wrong answers.
- Options, measured on the 40 questions with an answer in the notes and no earlier messages: A) best 3 always, 4th to 6th from a score of 0.3: 38/40 get every needed passage, 4.1 passages on average / B) always 6: 38/40, 6.0 passages / C) the cutoff of 10: 30/40, 2.0 passages.
- Chosen (Harshal): **A**. `ALWAYS_KEPT = 3` in `rag/retriever.py`, `RERANKER_MIN_SCORE` default 0.3 (now 1, measured again for the new reranker, D-035).
- Eval: 48 hard questions (22 known, 26 new: two passages, typos, Hinglish, false assumptions, adding up, follow-ups). Answers by gpt-oss-120b on Groq, judged by Claude Haiku 5.5 through Claude Code, so judging uses no Groq requests. One run each:

  | | cutoff 10 | best 3 always |
  |---|---|---|
  | correct | 30/48 | 42/48 |
  | grounded | 43/48 | 42/48 |
  | citations right | 45/48 | 43/48 |
  | journal, right passage sent / MRR (`eval_rag.py`) | 14/15, 0.87 | 15/15, 0.93 |

  The 4 unrelated questions ("capital of France") still get "not in the documents", also with 3 unrelated passages in the prompt.
- Still wrong: the model adds things the passages don't say or cites the wrong passage; it accepts a false assumption ("when did Zentrix reject me?"); follow-up questions are searched without the earlier messages; heavy typos and one table-like recap are missed by the search.
- Tradeoff I accept: an unrelated question now also shows "3 sources", and each question costs more Groq tokens (about 4 passages instead of 2).

## D-035: Embeddings and reranker on Cloudflare Workers AI (2026-12-25)

- Problem: task 2 of D-033. PyTorch and the two local models need far more memory than Render's free 512 MB.
- Chosen (Harshal, with D-033): Cloudflare Workers AI runs both models. Free: 10,000 neurons (its unit of AI work) a day, no card; over that, requests fail instead of costing money.
- **Embeddings: the same `bge-base-en-v1.5`, with `pooling: "cls"`.** The vectors match the local model's (similarity 1.00000 on 145 passages and 48 questions), so nothing had to be indexed again.
- **Reranker: `bge-reranker-base`**, the one Cloudflare hosts (replaces MiniLM, D-025). Its scores are already 0-1; we show 0-100.
- **`RERANKER_MIN_SCORE` 0.3 → 1**, for the 4th to 6th passage. On the 40 hard questions with an answer (D-034), "every needed passage sent" / passages sent on average: from 10: 39, 3.5; from 3: 39, 4.0; **from 1: 40, 4.5**; from 0.3: 40, 4.9. MiniLM at 0.3: 38, 4.1.
- Errors: a busy or unreachable Cloudflare gets one more try after a second, then 502. The daily limit gives 429 "Today's free AI limit is used up"; a document being indexed at that moment becomes `failed` with that message.
- Texts over the model's 512 tokens are cut by Cloudflare, not refused.
- Measured with the real app on the laptop (Windows):

  | | before | now |
  |---|---|---|
  | installed Python packages | 3,753 MB | 150 MB |
  | memory after the start / peak, also indexing a 200-page PDF (726 chunks) | not measured with this reader | 125 MB / 254 MB |
  | notes: right passage sent / MRR (`eval_rag.py`) | 17/17, 1.00 | 17/17, 0.93 |
  | journal: right passage sent / MRR | 15/15, 0.93 | 15/15, 0.96 |

  One question: ~0.12 s for its embedding, ~0.45 s (at most 0.94 s) for reranking.
- Tradeoff I accept: the full text of every document now goes to Cloudflare; without internet, search doesn't work; the free daily limit is shared by all users. The answers were not judged again with the new reranker: that is part of the quality work after the deployment.
- Revisit if: the daily limit is reached often, or Cloudflare removes one of the models (another embedding model means indexing every document again).

## D-036: Harder eval questions, Claude Haiku as the judge (2026-12-26)

- Problem: the eval of D-034 (26 new hard questions, Haiku as judge) lived only in temporary scripts, and the script in the repo spent half of Groq's 100 free requests a day on judging.
- Chosen (Harshal): `eval_questions.json` gets a third set, `hard` (26 questions: two passages, adding up, false assumptions, typos, Hinglish, follow-ups), and 22 older questions are marked hard too. `eval_rag.py --answers` asks only these 48. Groq only writes the answers; Claude Haiku judges through the `claude` command and Harshal's own Claude account.
- Answers are saved in `scripts/eval_answers.json` (not in git) and used again only if the prompt, the passages and the model are unchanged, so a run that hits a limit can be continued. A full run takes ~20 minutes (Groq allows 8,000 tokens a minute).
- Tradeoff I accept: the judge needs Claude Code on the laptop.

## D-037: Stricter answer rules, marked source borders (2026-12-26)

- Problem: 8 of the 10 failed answers of D-034 had the right passages: the model added its own facts, left out points, mixed up who said what, believed a false assumption or cited the wrong passage. And a planted instruction in a document was obeyed in earlier runs (D-032).
- Chosen (Harshal): new rules in `SYSTEM_PROMPT` (`rag/generator.py`): only facts from the sources, say what is missing, correct a false assumption first, include every point, keep people and events apart, never claim completeness, check each citation. Each source stands between `<source>` tags, which its own text can't close. With web results the prompt also gets today's date and asks to say how old the information is.
- Eval, 48 hard questions, one run each. The new run measures D-035, D-037 and D-038 together:

  | | before (MiniLM, old prompt, D-034) | now |
  |---|---|---|
  | correct | 42/48 | **45/48** |
  | grounded | 42/48 | **45/48** |
  | citations right | 43/48 | **48/48** |
  | all three | 38/48 | **43/48** |
  | every needed passage sent (`hard` set) | not measured the same way | 24/24 |

- Still wrong: one addition error (500 + 2,350 + 640 + 120 = "2,610", right is 3,610); "On which date did Zentrix reject me?" is no longer believed, but the answer leaves out that it was a waitlist; one missing point of feedback; one mix-up of the interviewer's feedback and the user's own notes; one added sentence in a comparison.
- Tradeoff I accept: ~350 more tokens per question. One run has some luck in it: a difference of one or two questions says little.

## D-038: Follow-up questions are rewritten before the search (2026-12-26)

- Problem: the search sees only the new question. "Why was I rejected there?" found the wrong company's passages.
- Options: A) a small model rewrites the question with the names from the chat / B) add the previous question to the search text (free, but wrong when the topic changes).
- Chosen: **A** (recommended in the plan Harshal approved). `write_search_question` in `rag/generator.py` with the title model (gpt-oss-20b), only when the chat has earlier messages. The documents and the web are searched with the rewritten question; the answer and the chat keep the user's own words.
- Measured: ~0.4 s per follow-up. All 3 follow-ups of the eval get the needed passage (1 of 3 before) and a right answer; a new topic is left unchanged.
- If the model fails or returns something that isn't a question, the search uses the question as it is.
