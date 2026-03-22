# Plan: Local Conversation Summarizer & Daily Journal

## What we're building

A single-user, privacy-first web app that runs entirely on localhost. You speak;
the app transcribes and summarizes. You write; the app stores and optionally
reflects. No cloud, no auth, no multi-user concerns.

### Decisions locked in

| Concern | Decision |
|---|---|
| Audio capture | Browser MediaRecorder → POST audio file to backend on stop |
| Transcription | `faster-whisper` (CTranslate2), run in FastAPI background task |
| Summarization | Ollama (local LLM, model name configurable via env var) |
| Storage | SQLite + `aiosqlite` + SQLAlchemy async, WAL mode |
| Migrations | Alembic |
| Background jobs | `asyncio` background tasks within the FastAPI process |
| Status updates | Client polls `GET /recordings/{id}` every 2 s until terminal status |
| Audio retention | Raw audio deleted from disk after successful transcription |
| Failure handling | Mark as `failed`; user retries via `POST /recordings/{id}/retry` |
| Frontend | FastAPI serves static HTML/JS at `/` |

---

## Directory structure

```
devsecops-demo/
├── docs/
│   └── adr/
│       ├── ADR-001-background-job-strategy.md
│       ├── ADR-002-audio-capture-protocol.md
│       ├── ADR-003-status-polling-vs-sse.md
│       ├── ADR-004-whisper-invocation.md
│       └── ADR-005-sqlite-concurrency-and-migrations.md
├── specs/
│   ├── features/
│   │   ├── recording_conversation.feature
│   │   ├── conversation_history.feature
│   │   └── journal.feature
│   └── openapi/
│       └── openapi.yaml
├── app/               # FastAPI application (Phase 2)
├── pyproject.toml     # Phase 2
└── PLAN.md            # this file
```

---

## Phase 1 deliverables (this branch)

### 1. OpenAPI spec — `specs/openapi/openapi.yaml`

Full OpenAPI 3.1 spec covering all routes below.

**Recording routes**

| Method | Path | Status codes |
|---|---|---|
| `POST` | `/recordings/start` | 201, 409 |
| `POST` | `/recordings/stop` | 202, 404 |
| `GET` | `/recordings` | 200 |
| `GET` | `/recordings/{id}` | 200, 404 |
| `POST` | `/recordings/{id}/summarize` | 202, 404, 422 |
| `POST` | `/recordings/{id}/retry` | 202, 404, 409 |

**Journal routes**

| Method | Path | Status codes |
|---|---|---|
| `POST` | `/journal/entries` | 201, 409 |
| `GET` | `/journal/entries` | 200 |
| `GET` | `/journal/entries/{date}` | 200, 404 |
| `PATCH` | `/journal/entries/{date}` | 200, 404 |
| `POST` | `/journal/entries/{date}/summarize` | 202, 404 |

**System route**

| Method | Path | Status codes |
|---|---|---|
| `GET` | `/health` | 200 |

**Recording status lifecycle**

```
recording → transcribing → summarizing → complete
                 ↓               ↓
               failed          failed
```

**Notable schema decisions**
- Audio file path is *not* exposed in the API (deleted post-transcription)
- `RecordingDetail` adds `transcript` and `summary` (nullable) to `RecordingSummary`
- Journal entries have one-per-date uniqueness enforced at 409
- PATCH on a journal entry clears `summary` back to null (stale summary)
- `GET /health` returns `{"whisper": "ok"|"unavailable", "ollama": "ok"|"unavailable"}`

### 2. Gherkin features — `specs/features/`

Three feature files covering:
- `recording_conversation.feature` — full start/stop/transcribe/summarize/retry lifecycle
- `conversation_history.feature` — list, filter by date, view detail, view in-progress
- `journal.feature` — create, retrieve, update, summarize, one-per-day constraint

### 3. ADRs — `docs/adr/`

Five ADR files (Decision status: **Accepted** for all five, per choices above):

| ADR | Decision |
|---|---|
| ADR-001: Background jobs | `asyncio` background tasks; no separate queue |
| ADR-002: Audio capture | Browser MediaRecorder → multipart POST on stop |
| ADR-003: Status updates | Client polling on 2 s interval |
| ADR-004: Whisper invocation | `faster-whisper` in-process, model size configurable via env |
| ADR-005: SQLite concurrency | SQLAlchemy async + `aiosqlite` + WAL + Alembic |

---

## Open questions deferred to Phase 2

- Which Ollama model is default? (Env var `OLLAMA_MODEL`, suggested default: `llama3`)
- Which Whisper model size is default? (Env var `WHISPER_MODEL`, suggested default: `base`)
- Should PATCH /journal/entries/{date} auto-clear summary, or leave it? (Plan: clear it)
- Transcript editing (no PATCH /recordings/{id} in Phase 1; evaluate in Phase 2)
- Timezone policy: all dates treated as server local time; document in README
