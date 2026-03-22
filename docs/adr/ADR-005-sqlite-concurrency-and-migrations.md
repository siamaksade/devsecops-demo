# ADR-005: SQLite Concurrency and Schema Migration Strategy

- **Status**: Accepted
- **Date**: 2026-03-22

## Context

The application uses SQLite for all local persistence (recordings, transcripts,
summaries, journal entries). FastAPI runs an async event loop; background
transcription and summarization jobs run in threads (per ADR-001). We need:

1. Safe concurrent reads and writes from both the async event loop and threads
2. A reliable strategy for evolving the schema over time without manual file edits

## Options considered

**Option A — SQLAlchemy async + `aiosqlite` + Alembic**
SQLAlchemy's async engine wraps `aiosqlite`, giving non-blocking database
operations from coroutines. WAL (Write-Ahead Logging) mode is enabled at
connection time to allow concurrent readers alongside a writer. Alembic manages
versioned migrations via Python scripts. Well-understood stack, strong type
safety with SQLAlchemy ORM models.

**Option B — `databases` library + raw SQL + manual migration table**
Lightweight async query library. Simpler than SQLAlchemy but requires hand-
writing all SQL and maintaining a custom migration tracker. Less boilerplate for
small projects, but scales poorly as the schema grows.

**Option C — SQLModel (SQLAlchemy + Pydantic unified) + Alembic**
SQLModel collapses SQLAlchemy ORM models and Pydantic schemas into one class
definition. Appealing for FastAPI projects, but auto-generated migrations from
class definitions can be fragile, and the library is younger than SQLAlchemy
core.

## Decision

Use **Option A**: SQLAlchemy async + `aiosqlite` + Alembic + WAL mode.

This is the most mature and well-documented stack. Keeping SQLAlchemy ORM models
separate from Pydantic response schemas (rather than using SQLModel) gives clearer
separation of concerns and makes Alembic migrations more predictable.

**SQLite WAL mode** is enabled on each new connection via a `@event.listens_for`
hook so concurrent reads from background threads do not block the FastAPI event
loop writer.

**Background thread writes**: threads from the thread pool executor obtain a
synchronous SQLAlchemy session (not async) to update recording status rows.
SQLite's WAL mode handles the concurrent write safely.

## Schema overview (initial)

```
recordings
  id              TEXT PRIMARY KEY
  label           TEXT
  status          TEXT   -- recording | transcribing | summarizing | complete | failed
  started_at      TEXT   -- ISO 8601
  stopped_at      TEXT   -- ISO 8601, nullable
  duration_seconds INTEGER, nullable
  transcript      TEXT   -- nullable
  summary         TEXT   -- nullable

journal_entries
  id              TEXT PRIMARY KEY
  date            TEXT UNIQUE  -- YYYY-MM-DD
  content         TEXT
  summary         TEXT   -- nullable
  status          TEXT   -- draft | summarizing | complete
  created_at      TEXT   -- ISO 8601
  updated_at      TEXT   -- ISO 8601, nullable
```

## Consequences

- `sqlalchemy[asyncio]`, `aiosqlite`, and `alembic` are added to `pyproject.toml`
- WAL mode must be set on each connection (not once globally); this is handled
  in the SQLAlchemy engine configuration
- Alembic `env.py` is configured to import models from `app.models` for
  auto-generation of migration scripts
- All schema changes must go through an Alembic migration; no ad-hoc `ALTER TABLE`
- The SQLite file path is configurable via `DATABASE_URL` env var
  (default: `sqlite+aiosqlite:///./data/journal.db`)
