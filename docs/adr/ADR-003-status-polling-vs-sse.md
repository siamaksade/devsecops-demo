# ADR-003: Status Update Delivery (Polling vs. Server-Sent Events)

- **Status**: Accepted
- **Date**: 2026-03-22

## Context

After the user stops a recording, the browser needs to know when transcription
and summarization have finished so it can update the UI from "Processing…" to
showing the transcript and summary.

Three common approaches exist for pushing (or simulating push) of server state
to a browser client over HTTP.

## Options considered

**Option A — Client polling**
The browser calls `GET /recordings/{id}` on a fixed interval (e.g., every 2 s)
until the status field reaches a terminal value (`complete` or `failed`).
Simple to implement — no special server infrastructure. Wastes a few HTTP
requests but on localhost this is negligible.

**Option B — Server-Sent Events (SSE)**
The server streams status updates over a long-lived HTTP response to a
`GET /recordings/{id}/status` EventSource endpoint. The browser receives push
updates as they happen. Clean and unidirectional. Requires the FastAPI endpoint
to hold the connection open while the background thread runs, coordinated via
an `asyncio.Queue` or an in-memory event bus per recording ID.

**Option C — WebSocket**
Bidirectional real-time channel. Overkill for this use case since the client
has no need to send data over the same channel.

## Decision

Use **Option A** (client polling at 2-second intervals).

SSE is the correct abstraction, but it adds coordination complexity (the background
thread must signal the FastAPI event loop when status changes). For a single-user
local app where the user is sitting in front of the browser, a 2-second polling
lag is imperceptible. The polling loop is self-contained in the client and
requires no server changes.

The polling implementation:
- Start polling after `POST /recordings/stop` returns 202
- Call `GET /recordings/{id}` every 2 s
- Stop when `status` is `complete` or `failed`
- Show a loading indicator between polls

## Consequences

- Simplest possible implementation; no SSE or WebSocket infrastructure
- Maximum UI latency after completion: 2 s (acceptable)
- On a very long recording (e.g., 2-hour meeting), the browser will make ~O(duration/2)
  polling calls during transcription — still negligible on localhost
- If SSE or WebSocket is desired in future, the polling loop is easy to swap out
  without changing the server API
