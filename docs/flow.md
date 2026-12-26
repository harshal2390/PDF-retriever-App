# Flows

Step-by-step flows of the main features. Spec: `docs/spec.md`. Decisions: `docs/decisions.md`.

## 1. Sign up / log in (D-004)

1. User submits the form → `POST /api/auth/register` (or `/login`).
2. Backend validates the body (pydantic), hashes the password with Argon2id (or verifies it), creates a JWT `{sub: user_id, exp: now + 1 day}`.
3. Response `{token, user}` → the page puts the user into the `getMe` cache and dispatches `loggedIn(token)`; the store listener saves the token in localStorage; `GuestRoute` redirects to `/`.
4. Every later request: the axios instance (`lib/axios.ts`) adds `Authorization: Bearer <token>` and calls the API's full address; the backend's CORS allows only the frontend's origin.
5. Backend `get_current_user`: decode + verify the JWT → load the user from the DB → 401 if anything fails.
6. Frontend gets a 401 → clears the token → goes to `/login` with a toast "Please log in again".
7. Logout: dispatch `loggedOut()` → the listener clears localStorage and the RTK Query cache. No request.

## 2. Upload a document (D-006, D-007)

```
Browser                       API                                Supabase Storage
  | POST /chats/{id}/documents  |                                       |
  | {filename,size} ----------->| check type, size, 20-doc limit         |
  |                             | insert row (pending_upload)            |
  |                             | create signed upload URL ------------->|
  |<---- 201 {document, url} ---|                                       |
  | PUT file ---------------------------------------------------------->|
  | POST /documents/{id}/complete ->| read real size + first bytes ---->|
  |                             | ok → status processing                 |
  |<---- 202 {document} --------| start background task                  |
  | poll GET /chats/{id} every 2s while anything is processing           |
```

The browser's PUT uses plain axios, not the app's `api` instance, so our JWT is never sent to Supabase. `complete` downloads the file once and hands its bytes to the background task.

Background task (`documents/ingest.py`, one document at a time, in a worker thread):
1. `documents/reader.py` (no OCR): headings, paragraphs and table rows → chunks (≤ ~400 tokens, never across a section, no overlap) with page / heading.
2. Embed "heading path + text" with bge-base-en-v1.5 on Cloudflare (D-035; not in the thread: it only waits for the network); store the plain text for display and keyword search.
3. One transaction: insert the chunks, set `ready`, `page_count`, `chunk_count`.
4. Error → `failed` + a readable `error_message` (too many pages, damaged file, no text found). Server restart → stuck `processing` rows become `failed` at startup.

Too long (over 200 PDF pages, or over 800 chunks for any type) → `failed` "This document is too long", checked before embedding.

Wrong cases: too big → 413; wrong extension → 415; real content doesn't match the type (first bytes, UTF-8 for text) → 415 and `failed`, the file is deleted; 21st document → 400; `complete` before the upload → 400; `complete` twice → 409.

## 3. Ask a question (D-010, D-011)

1. `QuestionBox` → `askQuestion` (RTK Query mutation) → `POST /api/chats/{id}/messages` `{question, model, web_search}`. The page shows the question at once with "Thinking…".
2. Backend checks (`chats/service.py` `ask_question`): chat is mine (404), model is allowed (422), there is something to search (400).
3. Chat has earlier messages → `write_search_question` rewrites the question with the names from the chat (gpt-oss-20b, ~0.4 s; failure → the question as it is, D-038). Embed it → hybrid search (vector top 20 + keyword top 20 with the `english` config, any word → RRF) → rerank with bge-reranker-base → the best 3, up to 6 if they score at least 1. Embedding and reranking run on Cloudflare; busy → one more try, daily limit used up → 429 (`rag/retriever.py` `find_relevant_chunks`). Web on → + 3 web results, searched at the same time (at most 6 s, `rag/web_search.py` `search_web`).
4. Number the sources: documents first, then web.
5. Prompt = system rules + last 6 messages + sources in `<source>` tags + question (the user's own words) → Groq returns the whole answer (`rag/generator.py` `generate_answer`).
6. Chat still called "New chat" → `generate_chat_title` (a failed title is only logged).
7. Save the question and the answer with `sources` in one commit, move the chat's `updated_at` → `201 {question, answer, chat_title}`.
8. The page adds both messages and the title to the cached chat (no reload); the sidebar list refreshes.
9. Any failure (429 busy, 502 Groq) → nothing is saved → toast, and the question text goes back into the box to try again.

## 4. Open a cited source

1. Click `[2]` → sources panel opens at source 2 (document, page or heading, passage).
2. "Open file" → `GET /api/documents/{id}/view-url` → signed URL valid 5 minutes.
3. PDF → new tab at `url#page=N`. DOCX/MD/TXT → download.

## 5. Delete

- Document: `DELETE /api/documents/{id}` → delete the storage file → delete the row (chunks cascade) → 204.
- Chat: `DELETE /api/chats/{id}` → delete all its storage files → delete the row (documents, chunks, messages cascade) → 204.
