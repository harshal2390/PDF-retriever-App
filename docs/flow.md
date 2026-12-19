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
1. Docling (OCR off) → HybridChunker (≤ 400 tokens of the embedding model, never across a section, no overlap) → chunks with page / heading path.
2. Embed "heading path + text" with bge-base-en-v1.5; store the plain text for display and keyword search.
3. One transaction: insert the chunks, set `ready`, `page_count`, `chunk_count`.
4. Error → `failed` + a readable `error_message` (too many pages, damaged file, no text found). Server restart → stuck `processing` rows become `failed` at startup.

Too long (over 200 PDF pages, or over 800 chunks for any type) → `failed` "This document is too long", checked before embedding.

Wrong cases: too big → 413; wrong extension → 415; real content doesn't match the type (first bytes, UTF-8 for text) → 415 and `failed`, the file is deleted; 21st document → 400; `complete` before the upload → 400; `complete` twice → 409.

## 3. Ask a question (D-010, D-011)

1. Composer → `POST /api/chats/{id}/messages` `{question, model, web_search}` via `fetch` (stream).
2. Backend checks: chat is mine (404), model is allowed (422), there is something to search (400).
3. Save the user message.
4. Embed the question → hybrid search (vector top 20 + keyword top 20 → RRF) → rerank → best 6. Web on → + 3 web results.
5. Send event `sources` (the numbered list).
6. Prompt = system rules + sources + last 6 messages + question → Groq stream → `token` events.
7. Save the assistant message with `sources`; send `done` (message ids).
8. First answer in the chat → generate a title → `title` event → sidebar updates.
9. Any failure → `error` event → toast. User presses Stop → the browser aborts → the backend saves the partial answer.

## 4. Open a cited source

1. Click `[2]` → sources panel opens at source 2 (document, page or heading, passage).
2. "Open file" → `GET /api/documents/{id}/view-url` → signed URL valid 5 minutes.
3. PDF → new tab at `url#page=N`. DOCX/MD/TXT → download.

## 5. Delete

- Document: `DELETE /api/documents/{id}` → delete the storage file → delete the row (chunks cascade) → 204.
- Chat: `DELETE /api/chats/{id}` → delete all its storage files → delete the row (documents, chunks, messages cascade) → 204.
