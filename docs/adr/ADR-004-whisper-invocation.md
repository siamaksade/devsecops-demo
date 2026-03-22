# ADR-004: Whisper Model Invocation Method and Size

- **Status**: Accepted
- **Date**: 2026-03-22

## Context

Speech-to-text transcription must run entirely on the local machine. The
de-facto open-source option is OpenAI's Whisper. We need to decide:
1. Which library wraps Whisper
2. Where it runs (in-process vs. subprocess)
3. Which model size is the default

## Options considered

**Option A — `openai-whisper` (original Python package)**
The reference implementation. Loads a PyTorch model in-process. Accurate but
slower on CPU than CTranslate2-based alternatives. Memory footprint varies by
model: `tiny` ~75 MB, `base` ~150 MB, `small` ~500 MB, `medium` ~1.5 GB.

**Option B — `faster-whisper` (CTranslate2 reimplementation)**
A drop-in reimplementation using CTranslate2. 2–4× faster than the reference
on CPU, with lower memory use at equivalent accuracy. Supports INT8 quantization
for further speedup. Well-maintained; widely used in production STT pipelines.
Same model size tiers as the reference.

**Option C — `whisper.cpp` CLI subprocess**
The highest-performance CPU option (GGML-quantized). Invoked as a child process,
which isolates memory but adds temp-file I/O overhead and subprocess lifecycle
management. Harder to install cross-platform.

## Decision

Use **`faster-whisper` in-process** (Option B).

`faster-whisper` provides the best balance of accuracy, speed, and ease of
installation via pip. Running it in-process (via a thread pool executor per
ADR-001) avoids subprocess coordination. INT8 quantization is available if
needed on lower-spec hardware.

**Default model**: `base` (configurable via `WHISPER_MODEL` environment variable).

Model size guidance:
- `tiny` — fastest, lower accuracy; suitable for clear single-speaker audio
- `base` — good balance for personal use (default)
- `small` — noticeably better accuracy, ~3–4× slower on CPU
- `medium` / `large` — high accuracy, requires a GPU for real-time use

## Consequences

- `faster-whisper` and its CTranslate2 dependency are added to `pyproject.toml`
- The model is loaded once at startup and held in memory for the lifetime of the
  server process (avoids per-request load latency)
- `GET /health` checks that the model can be instantiated and reports
  `"whisper": "ok"` or `"unavailable"` accordingly
- Model download happens on first run (~150 MB for `base`); subsequent starts
  load from the Hugging Face cache directory
- Changing model size requires restarting the server (`WHISPER_MODEL=small uvicorn ...`)
