"""
Background job logic: Whisper transcription and Ollama summarization.
These functions run in a thread pool executor (blocking I/O / CPU-bound).
"""
import asyncio
import logging
import os
import tempfile
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models import JournalEntry, Recording

log = logging.getLogger(__name__)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3")
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")

# Sync engine for use inside thread-pool workers
_SYNC_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./data/journal.db").replace(
    "sqlite+aiosqlite", "sqlite"
)
_sync_engine = create_engine(_SYNC_URL)

# Lazy-loaded Whisper model (loaded once on first use)
_whisper_model = None


def _get_whisper():
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        _whisper_model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
    return _whisper_model


def _update_recording(recording_id: str, **kwargs) -> None:
    with Session(_sync_engine) as session:
        rec = session.get(Recording, recording_id)
        if rec is None:
            return
        for k, v in kwargs.items():
            setattr(rec, k, v)
        session.commit()


def _update_journal(entry_id: str, **kwargs) -> None:
    with Session(_sync_engine) as session:
        entry = session.get(JournalEntry, entry_id)
        if entry is None:
            return
        for k, v in kwargs.items():
            setattr(entry, k, v)
        session.commit()


def _ollama_summarize(text: str) -> str:
    import httpx

    prompt = (
        "Summarize the following in 2-4 concise sentences. "
        "Focus on key points, decisions, and action items.\n\n"
        f"{text}"
    )
    resp = httpx.post(
        f"{OLLAMA_BASE_URL}/api/generate",
        json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()["response"].strip()


def transcribe_recording(recording_id: str, audio_path: str) -> None:
    """Run Whisper on the audio file, then kick off summarization."""
    try:
        model = _get_whisper()
        segments, _ = model.transcribe(audio_path, beam_size=5)
        transcript = " ".join(seg.text.strip() for seg in segments)
        _update_recording(recording_id, transcript=transcript, status="summarizing")
    except Exception:
        log.exception("Transcription failed for %s", recording_id)
        _update_recording(recording_id, status="failed")
        return
    finally:
        # Delete raw audio regardless of outcome
        try:
            Path(audio_path).unlink(missing_ok=True)
        except Exception:
            log.warning("Could not delete audio file %s", audio_path)

    summarize_recording(recording_id, transcript)


def summarize_recording(recording_id: str, transcript: str) -> None:
    try:
        summary = _ollama_summarize(transcript)
        _update_recording(recording_id, summary=summary, status="complete")
    except Exception:
        log.exception("Summarization failed for %s", recording_id)
        _update_recording(recording_id, status="failed")


def summarize_journal(entry_id: str, content: str) -> None:
    try:
        summary = _ollama_summarize(content)
        _update_journal(entry_id, summary=summary, status="complete")
    except Exception:
        log.exception("Journal summarization failed for %s", entry_id)
        _update_journal(entry_id, status="draft")


def check_whisper() -> bool:
    try:
        _get_whisper()
        return True
    except Exception:
        return False


def check_ollama() -> bool:
    import httpx
    try:
        resp = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
        return resp.status_code == 200
    except Exception:
        return False
