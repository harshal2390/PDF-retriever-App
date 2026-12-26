# DocuMind AI

Chat with your documents. Upload PDF, Word, Markdown or text files into a chat, ask questions about them, and get answers that cite the exact document, page or section, and passage. You can open the original file at the cited page, and turn on web search for a question.

## How it works

```
upload  → file storage → read (headings, paragraphs, tables) → chunks → embeddings → PostgreSQL
ask     → vector search + keyword search → merged → reranked → best passages → LLM → answer with [1] [2]
```

- **Hybrid search:** by meaning (pgvector) and by words (BM25, written in SQL), merged with Reciprocal Rank Fusion, then re-scored by a reranker.
- **Grounded answers:** the model gets the best 3 to 6 passages and is told to answer only from them. If the documents don't hold the answer, it is told to say so.
- **Small server:** files are read without AI models, and the embedding model and the reranker run on Cloudflare Workers AI, so the backend fits in 512 MB of memory.

Limits: 20 MB per file, 20 files per chat, 200 pages per PDF. Scanned files (images of text) are not supported. The search is built for English.

## Tech stack

| Part | What |
|---|---|
| Backend | Python 3.12, FastAPI (async), SQLAlchemy 2, Alembic, uv |
| Database | PostgreSQL 18 + pgvector |
| AI | Groq (answers), Cloudflare Workers AI (`bge-base-en-v1.5` embeddings, `bge-reranker-base`), Tavily (web search) |
| File storage | Supabase Storage, private bucket, signed links |
| Frontend | React 19, TypeScript, Vite, Redux Toolkit + RTK Query, Tailwind CSS, shadcn/ui |
| Tests and checks | pytest, ruff, oxlint, Prettier |

## Run it locally

You need Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js, PostgreSQL 17 or newer with pgvector 0.8 or newer, and free accounts at [Groq](https://console.groq.com/keys), [Cloudflare](https://dash.cloudflare.com) and [Supabase](https://supabase.com). A [Tavily](https://tavily.com) key is optional (web search).

**Backend** (API on http://localhost:8000, docs at `/docs`)

```bash
cd backend
cp .env.example .env              # then fill it in, see below
uv sync
uv run alembic upgrade head       # creates the tables in the database of DATABASE_URL
uv run fastapi dev app/main.py
```

**Frontend** (app on http://localhost:5173)

```bash
cd frontend
npm install
npm run dev
```

Optional demo data for local use: `uv run python scripts/seed.py` (from `backend/`) creates the user `user1@mail.com` / `Pass@123` with a chat of 5 indexed PDFs. Never run it against a public database: the password is in this file.

### Settings

Backend, in `backend/.env`:

| Name | What |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://user:password@host:5432/database` |
| `JWT_SECRET` | 32 or more random characters; signs the login tokens |
| `FRONTEND_URL` | the only website allowed to call the API, without a slash at the end |
| `GROQ_API_KEY` | answers and chat titles |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | embeddings and reranker; the token needs "Workers AI - Read" and "Workers AI - Edit" |
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_BUCKET` | file storage: a private bucket; the key is the secret one, for the backend only |
| `TAVILY_API_KEY` | optional: web search |

Frontend: `VITE_API_BASE_URL`, the API's address ending in `/api` (default `http://localhost:8000/api`).

## Tests and quality check

```bash
cd backend
uv run pytest                               # uses the real database; every test is rolled back
uv run ruff check .
uv run python scripts/eval_rag.py           # search quality on 65 questions about the demo chat
uv run python scripts/eval_rag.py --answers # also answers the 48 hard ones; Claude Haiku judges (needs Claude Code)

cd ../frontend
npm run lint
npm run build
```

## Deployment

Every service has a free plan. Set them up in this order:

1. **Database: Supabase Postgres.** Use the *Session pooler* address (port 5432) as `DATABASE_URL`, with `postgresql+asyncpg://` in front and `?ssl=require` at the end. Create the tables from your computer with `uv run alembic upgrade head`.
2. **Backend: Render**, a Python web service.
   - Root directory: `backend`
   - Build command: `uv sync --frozen --no-dev`
   - Start command: `uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Environment: the settings above with a new `JWT_SECRET`, plus `PYTHON_VERSION` set to a full 3.12 version (for example `3.12.12`)
3. **Frontend: Vercel**, root directory `frontend`, with `VITE_API_BASE_URL` = `https://<your-backend>/api`. `vercel.json` makes every address open the app, so reloading a page works.
4. Set `FRONTEND_URL` on Render to the Vercel address.

Limits of the free plans: Render sleeps after 15 minutes without visitors and needs about a minute to wake up; Groq allows 100 requests a day on the default model; Cloudflare allows 10,000 "neurons" (its unit of AI work) a day.

The text of uploaded documents is sent to Cloudflare (embeddings, reranking), and the passages that match a question to Groq (the answer).

## Project layout

```
backend/app/       auth, chats, documents, dashboard (router → service → models), rag (search and answers), core
backend/scripts/   demo data and quality check
frontend/src/      app (store, router), features (one folder each), components
docs/              spec.md (what it does), flow.md (step by step), decisions.md (why), handover.md (status)
```
