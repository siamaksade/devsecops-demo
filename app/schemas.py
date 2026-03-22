from datetime import datetime
from typing import Literal

from pydantic import BaseModel


# ── Recordings ──────────────────────────────────────────────────────────────

RecordingStatus = Literal["recording", "transcribing", "summarizing", "complete", "failed"]


class RecordingStarted(BaseModel):
    recording_id: str
    label: str | None
    status: str
    started_at: datetime


class RecordingStopped(BaseModel):
    recording_id: str
    status: str


class RecordingSummary(BaseModel):
    id: str
    label: str | None
    status: str
    started_at: datetime
    duration_seconds: int | None

    class Config:
        from_attributes = True


class RecordingDetail(RecordingSummary):
    transcript: str | None
    summary: str | None


class RecordingList(BaseModel):
    items: list[RecordingSummary]
    total: int
    limit: int
    offset: int


class JobQueued(BaseModel):
    id: str
    status: str


# ── Journal ──────────────────────────────────────────────────────────────────

JournalStatus = Literal["draft", "summarizing", "complete"]


class JournalEntrySummary(BaseModel):
    id: str
    date: str
    content_preview: str | None
    summary: str | None
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class JournalEntryDetail(BaseModel):
    id: str
    date: str
    content: str
    summary: str | None
    status: str
    created_at: datetime
    updated_at: datetime | None

    class Config:
        from_attributes = True


class JournalEntryList(BaseModel):
    items: list[JournalEntrySummary]
    total: int
    limit: int
    offset: int


# ── Health ────────────────────────────────────────────────────────────────────

class HealthStatus(BaseModel):
    whisper: Literal["ok", "unavailable"]
    ollama: Literal["ok", "unavailable"]
