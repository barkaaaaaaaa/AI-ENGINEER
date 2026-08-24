# Chat Sessions API

Minimal REST API for chat sessions backed by OpenAI, with per-message token
usage and cost tracking, session reset, and per-message model selection.
Built for the PRO BUSINESS CENTER AI Engineer test task (Step 3 core
implementation, Step 4 change request, Step 5 creative challenge — see
"Tests" below for what was added there).

**Stack:** Python 3.12, FastAPI, SQLAlchemy + SQLite (file-based, zero
setup — see "Known limitations"), OpenAI Python SDK.

## Prerequisites

- **Python 3.10 or newer** — check with `python --version` (or `python3
  --version` on macOS/Linux). If you don't have it, download from
  [python.org](https://www.python.org/downloads/).
- **Git** — to clone the repository.
- **An OpenAI API key with available balance** — create one at
  [platform.openai.com](https://platform.openai.com/api-keys). Without a
  positive balance, session/history endpoints will still work, but sending
  a message will fail with a `502` (see "Error handling" below).

## Setup & run — step by step

```bash
# 1. Clone the repository and enter it
git clone https://github.com/barkaaaaaaaa/AI-ENGINEER.git
cd AI-ENGINEER

# 2. Create and activate a virtual environment
python -m venv venv
# on Windows:
venv\Scripts\activate
# on macOS/Linux:
source venv/bin/activate
# Your terminal prompt should now start with "(venv)" — if it doesn't,
# the activation didn't work; re-run the command for your OS above.

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create your local environment file from the template
cp .env.example .env
# on Windows, use: copy .env.example .env

# 5. Open .env in any text editor and replace the placeholder with your
#    real OpenAI key:
#    OPENAI_API_KEY=sk-your-key-here   ->   OPENAI_API_KEY=sk-...(your real key)

# 6. Start the server
uvicorn app.main:app --reload
```

You should see a line like `Uvicorn running on http://127.0.0.1:8000`.
Leave this terminal window open — the server keeps running there. A local
`chat.db` SQLite file is created automatically on first run; no separate
database setup is needed.

## Quick verification (no coding required)

The easiest way to check everything works, with no command-line tools
needed: open **`http://127.0.0.1:8000/docs`** in your browser. This is an
interactive page (Swagger UI) listing every endpoint, where you can click
"Try it out" on any of them, fill in the fields, and press "Execute" to
send a real request and see the response — directly in the browser.

Suggested check, in order:
1. `POST /sessions` → "Try it out" → Execute with an empty/default body →
   copy the `id` from the response.
2. `POST /sessions/{session_id}/messages` → paste the `id` → body
   `{"content": "Hello"}` → Execute → you should get a real reply plus
   token usage and cost.
3. `GET /sessions/{session_id}` → paste the same `id` → Execute → you
   should see the full history and the accumulated cost.
4. `POST /sessions/{session_id}/reset` → paste the same `id` → Execute →
   the `id` in the response is unchanged.
5. `GET /sessions/{session_id}` again → history is now empty, cost is 0.

If you prefer curl or an HTTP client instead of the browser, see "Example
requests" below and `requests.http` in the repo.

Interactive docs: `http://localhost:8000/docs`

## Tests (Step 5 creative challenge)

The one thing chosen to make this "noticeably better": an automated test
suite, closing the single gap the README itself flagged as deliberately
skipped for the Step 3 timebox. Everything that was previously checked by
hand — context history, reset behavior, per-message model selection, error
handling — is now pinned down with `pytest`, using a mocked OpenAI client
(no real/paid API calls run during tests) and an isolated SQLite file that
never touches your real `chat.db`.

```bash
pytest -v
```

Expected output ends with `19 passed`. (Requires the same `venv` +
`pip install -r requirements.txt` from the Setup section above — `pytest`
was already included there.)

19 tests, covering: session creation and defaults, sending a message
(reply/usage/cost, and that OpenAI actually receives the full prior
history, not just the latest message), `GET` history + accumulated cost,
404/400 error cases, reset (id unchanged, active history/cost cleared,
archived messages don't leak into the new context), and model selection
(explicit override recorded and billed correctly, unsupported model
rejected before any OpenAI call is made).

## API

| Method | Path | Description |
|---|---|---|
| `POST` | `/sessions` | Create a new chat session. Body: `{"title"?: str, "model"?: str}` |
| `POST` | `/sessions/{id}/messages` | Send a user message. Body: `{"content": str, "model"?: str}` — `model` optionally overrides the session default for this one message. Returns the model's reply + usage + cost. |
| `GET` | `/sessions/{id}` | Get the session, active message history, and accumulated cost (scoped to the current generation — see Reset below) |
| `POST` | `/sessions/{id}/reset` | Reset the session's active context. Session id is unchanged; a fresh, empty history starts; accumulated cost for the active context goes back to 0. |

### Example requests (curl)

```bash
# 1. Create a session
curl -X POST http://localhost:8000/sessions \
  -H "Content-Type: application/json" \
  -d '{"title": "Test session"}'
# -> {"id": "<session_id>", "title": "Test session", "model": "gpt-4o-mini", ...}

# 2. Send a message
curl -X POST http://localhost:8000/sessions/<session_id>/messages \
  -H "Content-Type: application/json" \
  -d '{"content": "What is the capital of France?"}'

# 3. Get full history + accumulated cost
curl http://localhost:8000/sessions/<session_id>

# 4. Send a message on a specific model for this one turn
curl -X POST http://localhost:8000/sessions/<session_id>/messages \
  -H "Content-Type: application/json" \
  -d '{"content": "Explain it in more depth", "model": "gpt-4o"}'

# 5. Reset the session (same id, fresh empty context, cost back to 0)
curl -X POST http://localhost:8000/sessions/<session_id>/reset
```

See also `requests.http` for the same requests in HTTP-file format
(works with the REST Client extension in VS Code / JetBrains HTTP client).

## Model & pricing

Default model: **`gpt-4o-mini`**. Configurable per-session via the
`model` field on session creation, or globally via `DEFAULT_MODEL` in `.env`.

Rates used (USD per 1,000 tokens, snapshot at time of writing, see
`app/services/pricing.py`):

| Model | Prompt / 1K | Completion / 1K |
|---|---|---|
| `gpt-4o-mini` | $0.00015 | $0.0006 |
| `gpt-4o` | $0.0025 | $0.01 |

Rates are **not** fetched live — a static table is used per the task spec.
Verified against OpenAI's public pricing as of August 2026. Update
`MODEL_PRICING` in `app/services/pricing.py` if OpenAI's published rates
change.

Cost per message is calculated from `usage.prompt_tokens` /
`usage.completion_tokens` returned by the OpenAI API, and stored on the
`assistant` message row. The session's `total_cost_usd` / `total_tokens`
(returned by `GET /sessions/{id}`) are aggregated with `SUM` over all
messages at read time, rather than kept in a running counter — this avoids
a counter drifting out of sync with the underlying rows if a request fails
partway through.

**Usage fields not accounted for:** the OpenAI SDK may return additional
usage sub-fields for some models (e.g. `cached_tokens`, `reasoning_tokens`
for o-series reasoning models). This implementation only reads
`prompt_tokens` / `completion_tokens` / `total_tokens`; any other sub-fields
are ignored and not billed for. Not relevant for the default `gpt-4o-mini`,
but worth noting if the model is swapped.

## Data model

- **Session** — `id`, `title`, `model` (default model), `status`,
  `current_generation`, `created_at`, `updated_at`
- **Message** — `id`, `session_id`, `role` (`user`/`assistant`), `content`,
  `generation`, `model` (model actually used for this message),
  `prompt_tokens`, `completion_tokens`, `total_tokens`, `cost_usd`, `created_at`

## Reset & model selection — design decisions

**Reset is a soft reset, not a delete.** `Session.current_generation` is an
integer that increments on every reset; every `Message` is tagged with the
`generation` it was created in. "Active" history/context/cost = messages
where `generation == session.current_generation`. Reset just bumps the
counter — the session id never changes, and old messages stay in the
database (excluded from active history, not deleted). Chosen over hard
delete because: it's non-destructive (no accidental data loss), the
storage cost at this scale is negligible, and it leaves an audit trail —
similar to how "clear conversation" works in most production chat
products. The trade-off is a slightly less trivial query (filter by
generation) instead of a plain `DELETE`.

**Model selection is per-message, not per-session.** `POST
/sessions/{id}/messages` accepts an optional `model` field; if omitted, it
falls back to the session's default model set at creation. The session's
default model itself is never changed by a message-level override — this
was an assumption made explicit in the Step 4 impact assessment. Cost is
always calculated from the model that was actually used for that specific
call (stored on the message row), so a session can legitimately mix models
across messages and each one is billed correctly. An unsupported model is
rejected with `400` *before* calling OpenAI, so no request/cost is wasted
on a model this service can't price.

## Error handling

| Case | Response |
|---|---|
| Session not found | `404` |
| Empty / invalid message content | `400` |
| OpenAI API call fails (rate limit, timeout, auth, etc.) | `502`, details logged server-side |
| Unknown model (no pricing entry) | `400` |
| Database error | `500`, transaction rolled back |

## Known limitations / out of scope for this timebox

- No authentication — single shared namespace of sessions.
- Full session history is sent as context on every message, with no
  truncation or summarization. Long sessions will eventually hit the
  model's context window; not handled here.
- No streaming responses (SSE/WebSocket) — synchronous request/response only.
- No automated test suite beyond what's covered in `tests/` (see "Tests"
  section) — that covers the core service/API layer with a mocked OpenAI
  client, but there's no CI pipeline running it automatically on push.
- No real migration tool (e.g. Alembic) — schema changes require deleting
  and recreating the local SQLite file. Fine for this timebox/scope; a
  production system would need proper migrations.
- Reset only affects the current session's active context; archived
  (pre-reset) generations are kept but there's no endpoint to view them —
  not required by the spec, so not built, to keep scope minimal.
- No rate limiting / retry-with-backoff on OpenAI API errors — a failed
  call surfaces as a `502` to the caller.
- SQLite is used for zero-setup local running; swapping to PostgreSQL only
  requires changing `DATABASE_URL` (SQLAlchemy handles the rest), no code
  changes needed.
