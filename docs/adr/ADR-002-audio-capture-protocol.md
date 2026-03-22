# ADR-002: Audio Capture and Upload Protocol

- **Status**: Accepted
- **Date**: 2026-03-22

## Context

The user starts recording from the browser. The audio must reach the FastAPI
backend so that faster-whisper can process it. We need to decide the transport:
when and how audio data moves from the browser to the server.

Key constraints:
- Single user on localhost; latency to server is negligible
- Audio format from browser MediaRecorder is WebM/Opus (default) or WAV
- Raw audio is **deleted after successful transcription** (not retained)

## Options considered

**Option A — Record fully in browser, POST complete file on stop**
The browser records the entire session using the MediaRecorder API. When the
user clicks Stop, the accumulated Blob is uploaded as a multipart/form-data
POST to `POST /recordings/stop`. Simple, stateless, resilient to mid-recording
network hiccups (audio lives in browser memory until explicitly sent).
Downside: if the browser tab is closed before Stop is clicked, audio is lost.

**Option B — Stream audio chunks over WebSocket in real time**
Audio chunks are sent to the server as they are produced by MediaRecorder
(e.g., every 250 ms). The server accumulates them into a temp file. Enables
live word-by-word transcription in principle, and is resilient to tab closure.
Downside: significantly more implementation complexity; live Whisper streaming
is non-trivial and `faster-whisper` does not natively stream chunk-by-chunk.

**Option C — Chunked HTTP upload (multipart resumable)**
A middle path: send chunks as sequential HTTP POSTs, assembled server-side.
More resilient than Option A but adds server-side assembly logic without the
clear advantage of Option B.

## Decision

Use **Option A** (MediaRecorder → full-file multipart POST on stop).

For a personal local tool where the user intentionally clicks Stop, the risk of
tab-closure data loss is acceptable. The implementation is straightforward:

1. Browser calls `POST /recordings/start` → receives `recording_id`
2. Browser starts `MediaRecorder` collecting into a `Blob`
3. Browser calls `POST /recordings/stop` with `multipart/form-data` containing
   `recording_id` and the `audio` blob
4. Server saves blob to a temp file, transitions status to `transcribing`,
   returns 202, then runs Whisper in a thread pool executor
5. On transcription success, temp file is deleted

## Consequences

- No WebSocket infrastructure required
- Audio upload is a single synchronous HTTP request; large recordings (> 1 hour)
  may take a few seconds to upload even on localhost — acceptable
- Tab closure before Stop = lost recording; the recording row stays in `recording`
  status and must be manually cleaned up or expired
- Consider a future cron/startup task to expire stale `recording`-status rows
  older than N hours (deferred to Phase 2)
