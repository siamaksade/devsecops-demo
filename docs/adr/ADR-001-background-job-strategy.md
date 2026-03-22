# ADR-001: Background Job Execution Strategy

- **Status**: Accepted
- **Date**: 2026-03-22

## Context

Transcription (Whisper) and summarization (Ollama) are long-running operations
that cannot block an HTTP request/response cycle. A `POST /recordings/stop` that
took 5–60 seconds to return would be unusable in the browser.

We need a mechanism to:
1. Kick off the job without blocking the response
2. Persist job state so the client can poll `GET /recordings/{id}` for updates
3. Handle failures and support manual retry

## Options considered

**Option A — `asyncio` background tasks within FastAPI**
FastAPI supports `BackgroundTasks`, which schedule a coroutine to run after the
response is sent, inside the same event loop. No extra processes or services.
Limitation: if the server process restarts mid-job, the task is silently lost.
State is tracked by updating the recording row in SQLite.

**Option B — Thread pool executor**
CPU-bound work (Whisper) does not play nicely with `asyncio`. Running it in a
`ThreadPoolExecutor` via `loop.run_in_executor` offloads the GIL-bound CPU work
to a thread without blocking the event loop. State still tracked in SQLite.
Slightly more complex than Option A, but correct for CPU-bound code.

**Option C — Celery + Redis/SQLite broker**
A full distributed task queue. Adds operational complexity (two extra processes,
a broker service) that is disproportionate for a single-user local app.

## Decision

Use **Option B** (thread pool executor via `asyncio.to_thread` / `run_in_executor`).

Whisper is CPU-bound Python code; running it directly in an `async` background
task would block the FastAPI event loop. `asyncio.to_thread` (Python 3.9+)
offloads it to a thread pool while keeping the coroutine-friendly interface.

The recording row in SQLite acts as the durable job-state store. If the server
restarts mid-job, the recording will remain in `transcribing` or `summarizing`
state indefinitely; the user can detect this via `/health` and retry manually
via `POST /recordings/{id}/retry`.

## Consequences

- No extra services required (no Redis, no Celery worker process)
- Server restart = silent job loss; this is acceptable for a local personal tool
- Maximum concurrency is bounded by the thread pool size (default: `min(32, cpu_count + 4)`)
- All state transitions (recording → transcribing → summarizing → complete/failed) are
  atomic SQLite row updates; no separate job-queue table is needed
