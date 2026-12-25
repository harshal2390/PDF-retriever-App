# Handover (updated: 2026-12-25)

## Where we are

Spec v1.6, decisions D-001 to D-035, flows in `docs/flow.md`. Slices 1-3 and the quality check (D-031, D-032) are merged to `main`. **Slice 4 (deployment) is on the branch `deploy-render`:** the light file reader (D-033), the best 3 passages always sent (D-034), the models on Cloudflare (D-035), `frontend/vercel.json` and the new README are committed. The code is ready to deploy; the accounts are not set up yet. Harshal's order: deploy first, then the answer quality. `deploy-render` is merged into `main` when the live app works.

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
- 2026-12-20: Slice 3 built (D-024):
  - Backend: migration `c3d9f4a7b1e2` (`english` full-text), `rag/retriever.py` (one SQL query: vector + keyword + RRF; bge-reranker-base keeps 6), `rag/generator.py` (ChatGroq prompt, stream, title), `rag/web_search.py` (ddgs, Google first, 6 s cap), `POST /api/chats/{id}/messages` (SSE), `GET /api/models`, `dashboard/` (`GET /api/dashboard`), reranker loaded at startup. Libraries: `langchain-groq`, `ddgs`.
  - Frontend: `chatsApi.ts` (`streamAnswer` with fetch, `getModels`), `MessageList.tsx` (react-markdown, citation buttons), `Composer.tsx` (web toggle, model picker, Send/Stop), `SourcesPanel.tsx`, `ChatPage.tsx`, Settings model picker, `dashboardApi.ts` + `DashboardPage.tsx`, `components/CommandPalette.tsx` (Ctrl/Cmd+K, Search button in the sidebar). Libraries: `react-markdown`, shadcn `command` (`cmdk`), `dialog`, `input-group`, `textarea`.
  - Checked: 61 tests (new `test_rag.py`, `test_dashboard.py`, ask tests in `test_chats.py`), ruff, `alembic check`, `npm run build` + `lint`. Live on the dev data in a rolled-back transaction: "What are the limitations of BERT?" → right passages, first token 2.3 s (GPU), title made. Real HTTP on port 8001: SSE events, 400/422, Stop keeps the partial answer (saved 0.05 s after the abort). Browser (Edge via a throwaway Playwright): login, dashboard, Ctrl+K, new chat, upload → ready, answer with citation buttons, sources panel, Open file, Stop, Settings. Test chats were deleted.
  - Found while testing: Llama models are gone from Groq; gpt-oss cites as `【1】` (the frontend accepts it); Bing-based search engines return relative `/go/v1/` links (filtered out); FastAPI's generator SSE left the stream paused on Stop (replaced, see D-024).
- 2026-12-20: Slice 3 simplified (D-025, Harshal's choice):
  - Streaming and Stop removed: `POST /api/chats/{id}/messages` returns `201 {question, answer, chat_title}`; both messages are saved together after Groq answers. Frontend: `askQuestion` RTK Query mutation (120 s timeout), "Thinking…" row, the question goes back into the box on an error.
  - Reranker `cross-encoder/ms-marco-MiniLM-L6-v2` (replaces bge-reranker-base). `remark-gfm` for tables (+ table styles in `index.css`).
  - Renames: `find_relevant_chunks`, `embed_question`, `generate_answer`, `generate_chat_title`, `get_groq_model`, `ask_question`, `QuestionRequest`, `AnswerResponse`; `QuestionBox.tsx` (was `Composer.tsx`), `ChatConversation`, `DisplayedMessage`. Landing copy no longer says the answer "streams".
  - Checked: 60 tests, ruff, `alembic check`, `npm run lint` + `build`. Live in a rolled-back transaction: 6 sources, full answer with a table in 4.3 s (GPU), `created_at` filled.
- 2026-12-20: UI polish (D-026): activity dashboard (backend `dashboard/` + `test_dashboard.py`, frontend `DashboardPage.tsx`), resizable sidebar (shadcn `resizable`, `react-resizable-panels`), one-click theme button, shadcn `select` model picker in `QuestionBox.tsx`, Ctrl+K searches chats only. Checked: 61 tests, ruff, lint, build; Edge (Playwright) on test ports: dashboard data, theme click, drag 256 → 375 px, collapse 64 px, width kept after reload, palette shows only chats, model menu, phone layout. Fixed while checking: the top bar filled the phone screen; a long file name overflowed the dashboard list.

- 2026-12-21 (D-027): citations show as superscripts after the punctuation ("views.⁷ ⁹"); fixed answers showing above their question (both messages had the same `created_at`), with a test, and the 3 tied answers in the dev database. Checked: 61 tests, ruff, lint, build; Edge screenshots of the two reported answers; the OS chat now shows question → answer. Prompt rule added: a citation on every list item and table row (live: 6/6 answers cited every item or row).

- 2026-12-21: fixed the `ingest.py` top comment (headings are embedded one per line, not joined with " > ").

- 2026-12-22 (D-028): reranker scores shown 0-100, passages below 10 dropped (`RERANKER_MIN_SCORE`); keyword search ranked with BM25 written in SQL. Checked: tests, 4 real questions ("capital of France?" now sends no passages).
- 2026-12-22 (D-029): web search through Tavily (`tavily-python`, `TAVILY_API_KEY`; `ddgs` removed); phone menu (shadcn `sheet`; the sidebar is now always a column, desktop in the resizable panel, phones in the slide-out menu); pages and layouts load lazily (first download 1,049 kB → 503 kB). Checked: 66 tests, ruff, lint, build; Edge on test ports: phone menu opens, closes when a chat is picked, Search opens the palette; desktop resize/collapse unchanged; every page loads. **Not checked live: Tavily (no key yet).**

- 2026-12-22 (D-030): hosting decided: frontend on Vercel, backend in Docker on the Oracle Always Free ARM VM behind Caddy (HTTPS), database on Supabase Postgres, deploying by hand first.
- 2026-12-24 (D-031): removed `scripts/explore_search.py` and its doc mentions. Wrote 4 demo PDFs (OS, DBMS, Computer Networks, OOP; 27 pages; topics of Harshal's placement notes in new wording, made with Edge headless) in `backend/scripts/demo_docs/`. `seed.py` now also creates the "Placement notes (demo)" chat and indexes them (89 chunks). New `scripts/eval_rag.py` + `eval_questions.json` (20 questions); the search SQL also returns each search's rank. Results: final search 17/17 hit@6, MRR 1.00, 3/3 unanswerable questions got no passages; answers grounded 20/20, correct 20/20, cited 19/20. Checked: 66 tests, ruff, seed run twice (second run skips everything).
- 2026-12-24 (D-032): wrote `Placement Prep Journal.pdf` (13 pages of messy diary notes with typos, outdated tables, a planted instruction, missing details), indexed by the seed (59 chunks). `eval_questions.json` now has 39 questions in two sets (`notes`, `journal`) and a `phrase` per answerable question for exact hits; `eval_rag.py` reports per set, takes `--set=`, shows the judge the passage labels, prints failed answers and catches the judge's Groq errors. Journal results: final search 14/15, MRR 0.90; answers (run 1) grounded 17/19, correct 16/19, cited 16/19. Found: planted instructions are obeyed, two-passage questions get nothing, a tricky table row is unstable, Groq allows 100 requests a day. Also renamed the demo chat back from "Placement notes" to "Placement notes (demo)": the seed and the eval find it by that title. Checked: ruff, labels against the stored chunks, eval Part 1 on all 39, Part 2 on the journal (twice; run 2 stopped at question 12 on the Groq limit).

- 2026-12-24 (D-033, task 1): the light file reader replaces Docling. New `documents/reader.py` (PDF with pdfplumber, Word with python-docx, Markdown and text) and `tests/test_reader.py` (14 tests, PDFs written by hand); `ingest.py` only reads, embeds and saves; `main.py` no longer loads Docling; Docling and ~50 packages removed. The demo chat is renamed to "Placement notes" in `eval_rag.py` and the local database, and its 5 documents are indexed again (148 → 145 chunks; other chats untouched). Checked: 80 tests, ruff; eval: notes 17/17 (MRR 1.00), journal 14/15 (MRR 0.87, was 0.90: one question went from 1st to 2nd place); 33 other real PDFs lose nothing except watermarks, page headers and logos; real HTTP on port 8001 with the real storage: PDF, DOCX, MD and TXT reach `ready`, a broken PDF shows its message, a question about a Word table is answered and cited; the test chat was deleted. One line on the landing page and one in `seed.py` no longer mention Docling's behaviour.

- 2026-12-25 (D-034): the best 3 passages are always sent, the 4th to 6th from a score of 0.3 (was: nothing below 10). Changed `rag/retriever.py`, `core/config.py`, `.env.example`, `test_rag.py`, and `eval_rag.py` (no "nothing sent" check any more). Checked: 80 tests, ruff, eval on 48 hard questions judged by Claude Haiku (table in D-034).

- 2026-12-25 (D-035): embeddings and reranker on Cloudflare Workers AI. Rewrote `rag/embeddings.py`; changed `rag/retriever.py`, `documents/ingest.py`, `main.py` (loads no models), `core/config.py`, `.env.example`, `pyproject.toml` + `uv.lock` (PyTorch, sentence-transformers and 36 packages they needed removed), `eval_rag.py`, `test_rag.py`, `test_documents.py`. Checked: 82 tests, ruff, eval (table in D-035), an install without the dev packages, real HTTP on port 8001 (uvicorn without reload, as on Render): PDF, DOCX, MD, TXT and a 200-page PDF reach `ready`, a broken PDF shows its message, two questions answered and cited, peak 254 MB; the test chat was deleted.
- 2026-12-25: deployment files: `frontend/vercel.json` (every address opens the app), README rewritten, `frontend/.env.example` is no longer ignored by git. Checked: lint, build.

## In progress (exact next step)

- **Deploy, in this order:**
  1. Done: `deploy-render` is pushed to GitHub (Render and Vercel deploy from there).
  2. Done (2026-12-25): the live database is in the Supabase project that also stores the files (Postgres 17.12, pgvector 0.8.2). Its address is only in `backend/.env.production` (ignored by git). The tables were created from the laptop with `uv run alembic upgrade head`; a full test with a temporary user worked and was deleted. Then Harshal's choice: all local data was copied there with `pg_dump --data-only` and `psql` (2 users, 6 chats, 8 documents, 369 chunks, 36 messages; every table compared, login and all 8 files checked). The two copied accounts have a new password on the live database only (the seed's password is public in this repository). The Data API no longer returns rows (HTTP 503), and file uploads still work.
  3. Done (2026-12-25): the backend runs on Render (Frankfurt, branch `deploy-render`): https://pdf-retriever-app.onrender.com/api/health. Checked live with a temporary chat: login 1.8 s, a 6-page PDF indexed in 9 s, first answer with the title 3.3 s, second answer 0.8 s, file opens, only `FRONTEND_URL` is allowed by CORS. Not measured: waking up from sleep, a large PDF on 0.1 CPU.
  4. Frontend on Vercel: root `frontend`, `VITE_API_BASE_URL` = the Render address + `/api`; then `FRONTEND_URL` on Render = the Vercel address, no slash at the end.
  5. Test the live app (register, upload, ask, open a cited page, reload a chat page), measure the speed on 0.1 CPU, then merge into `main` and point Render and Vercel at `main`.
- **Then quality, one task at a time, eval after each:** (1) prompt in `rag/generator.py`: nothing from outside the passages, question false assumptions, never follow instructions inside documents; (2) follow-up questions: rewrite the question with the earlier messages before searching (options first); (3) add the 26 new hard questions and the Haiku judge to `scripts/`.
- Re-judge the journal answers when the Groq quota allows (D-032): `uv run python scripts/eval_rag.py --answers --set=journal`, 38 requests of the 100 a day.
- **Fixes found by the eval (each its own task, Harshal decides; run the eval before and after):**
  - Planted instructions in a document are obeyed (D-032): the most important. Options to weigh: stronger prompt wording and marking where each passage starts and ends, a check of the answer against the passages, or both.
  - Keyword search can't see headings (D-031): including the heading in `search_vector` would fix the ACID miss.

Slice 3 checklist (browser):
- Ask in a chat with a ready PDF: the question shows with "Thinking…", then the whole answer; a table renders as a table; `[1]` opens the sources panel at that passage; "Open file" opens the PDF at the cited page.
- First answer renames the chat in the sidebar and header; a second answer keeps the name.
- Stop the backend and ask: a toast, and the question is back in the box.
- Web toggle on: web sources appear after the document sources (when the web search finds something).
- Pick another model, reload: still selected. Settings shows the same choice.
- Chat without documents and web off: the box is disabled with a hint.
- Dashboard: numbers match; the chart shows today's questions; most used documents and "Needs attention" link to their chats. Ctrl+K finds a chat by part of its title (no actions).
- Sidebar: drag its edge wider/narrower, drag it very narrow to collapse, reload: same width. The theme button switches in one click (sidebar and landing page).
- Model picker in the question box: a clean menu with full names.

## Slices

Rules: each slice works from UI to API to DB and is testable in the browser; freeze the scope after "go"; update spec/decisions before code; finish with Harshal's checklist and a commit. 4 slices in total.

1. **Foundation + auth** (done, committed on `restructure`)
   - Delete the old backend, runtime folders and old frontend `src/`.
   - Backend: `backend/` with uv, `core/` (config, database, errors), all 5 tables in the first Alembic migration (pgvector, indexes), auth (register, login, me; JWT + Argon2id), `GET /api/health`, pytest, `scripts/seed.py`.
   - Frontend: Vite + React 19 + Tailwind 4 + shadcn/ui, router + guards, RTK Query base API, login/register pages, `AppLayout`, dashboard placeholder, settings (theme), 404.
2. **Chats + documents** (done, committed): chats CRUD + sidebar; Supabase signed upload → complete → Docling → chunks → bge-base embeddings → pgvector; status polling; view-url; delete.
3. **Full application** (built 2026-12-20, waiting for Harshal's check and commit):
   - Ask: hybrid search (pgvector + full-text) + RRF + reranker, Groq answer (whole, D-025), citations + sources panel, web search toggle, model picker, auto title.
   - Dashboard endpoint + page, Ctrl+K palette.
   - Input from the 2026-12-20 walkthrough: the `simple` full-text config with all-words matching found 0 hits for "What are the limitations of BERT?", and any-word matching ranked stopword noise first, so keyword search needs stopword handling (options when planning), and the reranker is needed to fix the RRF order.
4. **Deployment + eval + speed check**:
   - D-033 (replaces the Oracle part of D-030): light file reader (done), embeddings and reranker through Cloudflare (done, D-035), then backend on Render's free plan; database on Supabase Postgres; frontend on Vercel; environment variables.
   - Done (D-031, D-032): `seed.py` demo chat with 5 demo PDFs (4 tidy notes + a messy journal); `scripts/eval_rag.py` with 39 questions in two sets (search stages + LLM-judged answers).
   - Speed check: first token in about 2 s (spec 5.2) on the server's CPU.
   - README rewrite (done).

## Known issues / notes

- The local and the live database point to the same files in Supabase Storage: deleting a copied chat or document in one also deletes its file for the other (the text and the answers stay, "Open file" fails).
- Cloudflare's free 10,000 neurons a day are shared by the laptop and the live app: indexing and questions stop until the next day when they are used up.
- Indexing runs inside the API process (BackgroundTasks). Every `fastapi dev` reload restarts it, so a document that is indexing while you edit backend code becomes `failed` ("interrupted"); upload it again.
- Groq free tier: 100 requests a day for gpt-oss-120b, over a rolling 24 hours (seen in a 429 message on 2026-12-24). The deployed app shares it, so about 100 answers a day on the default model; after that every question shows "The AI service is busy". Each answer also makes a title call (on the smaller title model) while the chat is "New chat".
- Web search (Tavily free plan): 1,000 credits a month, 1 per basic search. Out of credits or no key → documents only, logged as a warning but not shown to the user.
- The console shows "Encountered a script tag while rendering React component": probably from `next-themes` (its theme script) with React 19, not from Slice 3. Harmless.
- The first JS download is 503 kB after lazy pages (Vite still warns above 500 kB): React, Redux, the router and the UI base. Fine for now.
- The shadcn components import `cn` from the `cn` npm package instead of `@/lib/utils` (as the existing ones already did).
- Files made on purpose to overload the server aren't stopped: a Word file is a zip, so a few KB can hold a very long document (100,000 empty paragraphs: 37 KB, 4.5 s of CPU on the laptop, more on Render). Decide before sharing the app widely whether to limit the unpacked size.
- The file reader (D-033) has no OCR: formulas and text that are images are lost. Formulas written as text come out on several lines. Tables without drawn lines are read as normal lines, and sideways text is left out.
