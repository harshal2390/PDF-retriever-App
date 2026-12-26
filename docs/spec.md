# DocuMind AI — Product Spec

> Version 1.7 (2026-12-26: stricter answer rules, follow-ups rewritten before the search, D-037, D-038). Version 1.6 (2026-12-25: the best 3 passages are always sent, D-034; embeddings and reranker on Cloudflare, D-035). Version 1.5 (2026-12-24: light file reader instead of Docling, D-033). Version 1.4 (2026-12-22: reranker cutoff, BM25 keyword ranking, Tavily web search, phone menu, D-028, D-029). Version 1.3 (2026-12-20: activity dashboard, resizable sidebar, one-click theme, search-only quick search, D-026). Version 1.2 (2026-12-20: whole answers instead of streaming, MiniLM reranker, Markdown tables, D-025). Version 1.1 (2026-12-20: Slice 3 details, D-024). Version 1.0: 2026-12-18. Decisions behind this spec are in `docs/decisions.md` (D-numbers). Step-by-step flows are in `docs/flow.md`.

## 1. What it is

DocuMind AI lets a user create chats, upload documents into a chat, and ask questions about them. Every answer is grounded in that chat's documents (and, if the user turns it on, the web) and cites its sources as `[1] [2]`, pointing to the document, page or section, and passage. The user can open the original file to check.

Core idea: **upload → index → ask → answer with verifiable citations.**

## 2. Users

- One role: **user**. A user sees only their own chats, documents and messages.
- No admin panel, teams or sharing.

## 3. Features (v1)

### 3.1 Account

- Sign up with name, email, password (8–72 characters). Signing up also logs you in.
- Log in, log out. Logout removes the token in the browser (D-004).
- The login error is always "Invalid email or password".

### 3.2 Chats

- Create, rename, delete a chat. Deleting a chat deletes its documents (files and chunks) and messages.
- Sidebar: one flat list of chats, most recently active first. On desktop its width can be dragged (200–420 px) or collapsed to icons; the width is remembered in the browser (D-026). On phones a top bar's menu button slides the same sidebar in from the left (D-029). The theme button in the sidebar and on the landing page switches light ↔ dark in one click.
- A new chat is titled "New chat" until the first answer gives it a short automatic title (3–5 words).

### 3.3 Documents (belong to one chat, D-001)

- Upload into the open chat: **PDF, DOCX, Markdown (.md), plain text (.txt)** (D-008).
- Limits: **20 MB** per file, **200 pages** per PDF, **800 chunks** per document (about 200 dense pages; Word/Markdown/text have no pages), **20 documents** per chat. Several files can be picked at once; each is uploaded on its own.
- Each document shows a status: `pending_upload` → `processing` → `ready` or `failed` (with a reason). The chat updates the status by itself until all are finished.
- Scanned PDFs (no text layer) and images are not supported: they fail with "No text found. Scanned files aren't supported."
- Open the original file: PDFs open in a new tab at the cited page; DOCX/MD/TXT download.
- Delete a document (removes the file and its chunks).

### 3.4 Asking questions

- Type a question → the question shows at once with "Thinking…"; the whole answer appears when the model has finished (no streaming, D-025).
- Answers cite sources as `[1]`, `[2]`. Clicking a citation opens the sources panel at that source: document name, page (PDF) or section heading, the passage, and a button to open the original file. Web sources show title + link.
- **Web search toggle** in the composer, **off by default**, sent with each question.
- **Model picker** (a select menu) in the question box and in Settings: a fixed list of Groq models from the server config, read with `GET /api/models` (D-024). The choice is remembered in the browser and sent with each question.
- Follow-up questions work ("Why was I rejected there?"): the question is rewritten with the names from the chat before the search (D-038), and the last 6 messages are sent to the model as history.
- If the documents (and web, when on) don't contain the answer, the assistant says so instead of guessing.
- Asking is possible once at least one document is `ready`, or with web search on.

### 3.5 Dashboard

- Counts: questions asked (and in the last 7 days), chats, documents (and PDF pages indexed), storage used.
- "Needs attention": documents still indexing or failed (shown only when there are some).
- Questions per day for the last 14 days (UTC days), as a bar chart.
- Most used documents: the 5 documents used in the most answers.
- 5 most recent chats and 5 most recent documents. Every listed document or chat links to its chat (D-026).

### 3.6 Settings

- Default model, theme (light / dark / system). Both are stored in the browser only.

### 3.7 Quick search

- `Ctrl/Cmd + K`: a search box that filters chats by title and jumps to one (no other actions, D-026). Runs in the browser on the chat list (no extra endpoint).

## 4. Out of scope (v1)

- OCR, images, scanned PDFs, PPTX/XLSX and other file types.
- A library of documents shared between chats (a file belongs to one chat).
- Archiving chats.
- Forgot password, email verification, refresh tokens, "log out of all devices".
- Sharing, teams, admin, billing.
- A separate job queue / worker process (D-007).
- Rate limiting per user (Groq's own limits apply; the user gets a clear message).

## 5. RAG pipeline

### 5.1 Indexing (after upload, in the background, D-007)

1. Download the file from Supabase Storage. Check it is really the claimed type (first bytes: `%PDF`, DOCX zip header; MD/TXT must decode as UTF-8) and within the size limit.
2. Read it with `documents/reader.py` (pdfplumber for PDF, python-docx for Word; no OCR) into headings, paragraphs and table rows (D-033).
3. Cut that into chunks of at most ~400 tokens. A chunk never mixes two sections, and keeps its page number (PDF) and its heading: the nearest one for PDFs, the full path ("Installation > Windows") for Word and Markdown.
4. Embed all chunks with **bge-base-en-v1.5** (768 numbers each, D-022) on Cloudflare Workers AI, 100 texts per request (D-035).
5. In one transaction: insert the chunks, set `status = ready`, `page_count`, `chunk_count`.
6. On any error: `status = failed` + a readable `error_message`.

### 5.2 Answering (per question, D-010, D-011)

1. Check: chat is mine (404), model allowed (422), something to search (400).
2. If the chat has earlier messages: a small model (gpt-oss-20b) rewrites the question so that it can be searched without them; on failure the question is used as it is (D-038). Embed it (with bge's query instruction).
3. **Hybrid search** inside this chat's ready documents: top 20 by vector similarity (pgvector, cosine) + top 20 by keywords (`english` config: stopwords dropped, words stemmed, a chunk matches if it has **any** of the question's words, D-024; ranked with **BM25** written in SQL, D-028), merged with **Reciprocal Rank Fusion**.
4. **Rerank** the merged candidates (up to 40) with a cross-encoder (`bge-reranker-base` on Cloudflare Workers AI, D-035), scores shown 0-100; always keep the best **3**, and the 4th to 6th only from a score of **1** (D-034, D-035). When the documents don't answer the question, these passages are unrelated and the model says the documents don't contain the answer.
5. If web search is on: add 3 web results (Tavily search API, D-029; without a key or on failure, documents only). The web search runs at the same time as steps 2-4.
6. Build the prompt: system rules (D-037) + last 6 messages + numbered sources, each between `<source>` tags + question; with web results also today's date.
7. Ask Groq for the whole answer.
8. While the chat is still titled "New chat", generate the title from the question and answer.
9. Save the question and the answer (with its sources) together, move the chat's `updated_at`, and return `201 {question, answer, chat_title}`. A failure before this step saves nothing, so the user can simply ask again.

Each message's `sources` is a list of `{index, type: "document", document_id, filename, file_type, page_number, heading, content}` or `{index, type: "web", title, url, content}`.

**Speed target:** the whole answer in a few seconds (measured on the laptop on 2026-12-25: 3.0 s with the title, 1.1 s without). The search part takes about 0.6 s, most of it the reranker on Cloudflare. To measure again on Render.

## 6. Database (PostgreSQL + pgvector, D-003)

5 tables. Ids are UUIDs, times are `timestamptz` (UTC).

### users
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| name | text | |
| email | text, unique | stored lower-case |
| password_hash | text | Argon2id |
| created_at, updated_at | timestamptz | |

### chats
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users, cascade | |
| title | text | default "New chat" |
| created_at | timestamptz | |
| updated_at | timestamptz | moves on every new message (sidebar order) |

### documents
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| chat_id | uuid FK → chats, cascade | the chat it belongs to |
| user_id | uuid FK → users, cascade | owner; makes ownership checks and dashboard counts one simple query |
| filename | text | original name, shown in the UI |
| file_type | text | `pdf` / `docx` / `md` / `txt` (check constraint) |
| size_bytes | int | |
| storage_path | text, unique | `{user_id}/{chat_id}/{document_id}.{ext}` — never the user's filename |
| status | text | `pending_upload` / `processing` / `ready` / `failed` (check constraint) |
| error_message | text, null | |
| page_count | int, null | PDFs only |
| chunk_count | int | default 0 |
| created_at, updated_at | timestamptz | |

### document_chunks
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| document_id | uuid FK → documents, cascade | |
| chunk_index | int | order in the document |
| content | text | |
| heading | text, null | section path, for citations |
| page_number | int, null | PDFs only |
| embedding | vector(768) | HNSW index, cosine |
| search_vector | tsvector, generated from `content` (`english` config, D-024) | GIN index, keyword search |

### messages
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| chat_id | uuid FK → chats, cascade | |
| role | text | `user` / `assistant` (check constraint) |
| content | text | |
| sources | jsonb | citations shown with the answer (a snapshot; stays readable if the document is deleted). `[]` for user messages |
| created_at | timestamptz | |

Relations: `users 1─* chats 1─* documents 1─* document_chunks`, `chats 1─* messages`.

## 7. API (`/api`, JSON, D-014)

Auth: `Authorization: Bearer <JWT>` on every route except `health`, `register`, `login`. A resource of another user answers **404**.

| # | Method | Path | Success | What |
|---|---|---|---|---|
| 1 | GET | /health | 200 | API + database status |
| 2 | POST | /auth/register | 201 | create account → `{token, user}` |
| 3 | POST | /auth/login | 200 | `{token, user}` |
| 4 | GET | /auth/me | 200 | current user |
| 5 | GET | /dashboard | 200 | counts, storage, 14-day question activity, most used documents, documents needing attention, recent chats + documents |
| 6 | GET | /chats | 200 | my chats (newest activity first) |
| 7 | POST | /chats | 201 | create a chat |
| 8 | GET | /chats/{id} | 200 | the chat + its documents + messages (also used to poll document status) |
| 9 | PATCH | /chats/{id} | 200 | rename |
| 10 | DELETE | /chats/{id} | 204 | delete with documents, files, messages |
| 11 | POST | /chats/{id}/documents | 201 | `{filename, size_bytes}` → document row + signed upload URL (type from the extension) |
| 12 | POST | /documents/{id}/complete | 202 | file is uploaded → check it, start indexing |
| 13 | GET | /documents/{id}/view-url | 200 | short-lived signed URL to open the original |
| 14 | DELETE | /documents/{id} | 204 | delete file + chunks |
| 15 | POST | /chats/{id}/messages | 201 | `{question, model, web_search}` → `{question, answer, chat_title}` (both saved messages) |
| 16 | GET | /models | 200 | `{models, default}`: the Groq models a question may use (D-024) |

## 8. Errors and status codes (D-014)

Every error body: `{"detail": "Readable message"}`; validation errors add `"fields": {"email": "Enter a valid email"}`. The frontend shows `detail` in a toast, and `fields` under the inputs.

| Code | When |
|---|---|
| 400 | Rule broken: chat already has 20 documents, nothing to search (no ready document and web off), file not uploaded yet |
| 401 | Missing, invalid or expired token → frontend logs out and goes to /login |
| 404 | Not found, or belongs to someone else |
| 409 | Email already registered; document not in the right status for this action |
| 413 | File too large |
| 415 | File type not supported, or the content doesn't match the type |
| 422 | Request body invalid (field errors) |
| 429 | The AI provider's rate limit was hit ("The AI service is busy, try again in a minute"), or Cloudflare's free daily limit ("Today's free AI limit is used up. Please try again tomorrow.") |
| 502 | Groq, Cloudflare or Supabase failed |
| 500 | Unexpected error: generic message to the user, details only in the server log |


## 9. Security

- Passwords: Argon2id. Same "Invalid email or password" for unknown email and wrong password.
- JWT: HS256, contains only the user id (`sub`) and expiry (1 day). Secret from `.env`, at least 32 characters; the app refuses to start without it.
- `get_current_user` loads the user from the DB on every request (a deleted user is blocked at once).
- Every query is scoped to the current user; others' resources answer 404.
- CORS: only the frontend origin from `.env`.
- Storage: private bucket. Only the backend holds the Supabase service key. Upload URLs are for one exact path; view URLs expire after 5 minutes.
- After upload, the backend checks the real file (type from first bytes, real size) before indexing. Storage paths are built from ids, never from filenames.
- Model output is rendered as Markdown **without raw HTML** (no `dangerouslySetInnerHTML`).
- Document and web text are treated as data: each source is marked with `<source>` tags it can't close itself, and the system prompt tells the model never to follow instructions found inside them (D-037).
- Secrets live only in `.env` (gitignored); `.env.example` lists the names.

## 10. Pages

| Route | Page | Access |
|---|---|---|
| / | Landing page (product, how it works, features, FAQ) | all; shows "Go to dashboard" when logged in |
| /login, /register | auth | logged out only |
| /dashboard | Dashboard | logged in |
| /chats/:chatId | chat: messages, composer, documents + sources panel | logged in |
| /settings | default model, theme | logged in |
| * | Not found | all |

"New chat" creates a chat and navigates to `/chats/:chatId`.

## 11. Tech stack

- **Backend:** Python 3.12, uv, FastAPI (async), SQLAlchemy 2.0 async + asyncpg, Alembic, pydantic-settings, PyJWT, pwdlib (Argon2), Supabase Python client (storage), pdfplumber + python-docx (reading files, D-033), LangChain (Groq chat model, prompts), httpx (embeddings + reranker on Cloudflare Workers AI, D-035), tavily-python (web search, D-029). Tests: pytest + httpx; lint/format: ruff.
- **Frontend:** React 19 + TypeScript + Vite, react-router, Redux Toolkit + RTK Query, Tailwind CSS 4 + shadcn/ui, react-hook-form, sonner, react-markdown + remark-gfm (tables), axios (one instance; RTK Query uses it through `axiosBaseQuery`; asking a question is an RTK Query mutation with a 120 s timeout).
- **Services:** PostgreSQL 18 + pgvector, Supabase Storage, Groq API, Cloudflare Workers AI, Tavily.
- **Hosting:** frontend on Vercel; backend on Render's free plan (D-033); database on Supabase Postgres (D-030). Set up in Slice 4.

## 12. Backend structure (D-005)

```
backend/
  pyproject.toml  uv.lock  .env.example  alembic.ini
  alembic/                 # migrations
  app/
    main.py                # create app: CORS, error handlers, routers
    core/
      config.py            # Settings from .env
      database.py          # async engine, session, Base, get_db
      errors.py            # AppError + handlers → {"detail", "fields"}
      storage.py           # Supabase: signed upload/view URLs, download, delete
    auth/                  # models.py (User), schemas.py, service.py, router.py, dependencies.py (get_current_user)
    chats/                 # models.py (Chat, Message), schemas.py, service.py, router.py
    documents/             # models.py (Document, DocumentChunk), schemas.py, service.py, router.py, ingest.py
    dashboard/             # schemas.py, service.py, router.py
    rag/
      embeddings.py        # calls Cloudflare; embeddings (bge-base-en-v1.5)
      retriever.py         # hybrid search (SQL + RRF) + rerank
      generator.py         # Groq via LangChain: prompt, answer, title
      web_search.py
  tests/                   # conftest.py, test_<feature>.py (LLM, embeddings, storage mocked)
  scripts/
    seed.py                # test user + demo chat (uploads and indexes demo_docs/, D-031)
    eval_rag.py            # search and answer quality check (D-031, D-032, D-036)
    eval_questions.json    # 65 questions in 3 sets, with what answers each; 48 are marked hard
    demo_docs/             # 5 demo PDFs written for this project (4 tidy notes + a messy journal)
```

Layering: `router.py` (HTTP only) → `service.py` (logic + DB) → `models.py`. Routers never hold logic; services never touch `Request`/`Response`.

## 13. Frontend structure

```
frontend/src/
  main.tsx
  app/         store.ts  api.ts (baseApi + axiosBaseQuery, 401 → logout)  router.tsx (routes + guards)
  lib/         axios.ts (axios instance, token helpers, toApiError)  utils.ts
  features/
    auth/        LoginPage.tsx  RegisterPage.tsx  authApi.ts  authSlice.ts
    chats/       ChatPage.tsx  ChatList.tsx (sidebar)  MessageList.tsx  QuestionBox.tsx  SourcesPanel.tsx  chatsApi.ts
    documents/   DocumentsPanel.tsx (upload, status, open, delete)  documentsApi.ts
    landing/     LandingPage.tsx
    dashboard/   DashboardPage.tsx  dashboardApi.ts
    settings/    SettingsPage.tsx
  components/  AppLayout.tsx (resizable, collapsible sidebar)  shared.tsx (Logo, ThemeToggle)  CommandPalette.tsx  ui/ (shadcn)
  styles/index.css
```
