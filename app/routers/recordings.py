import asyncio
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models import Recording
from app.schemas import (
    JobQueued,
    RecordingDetail,
    RecordingList,
    RecordingStopped,
    RecordingStarted,
    RecordingSummary,
)
from app import services

router = APIRouter(prefix="/recordings", tags=["recordings"])

AUDIO_TEMP_DIR = Path(os.getenv("AUDIO_TEMP_DIR", "./data/audio_tmp"))
AUDIO_TEMP_DIR.mkdir(parents=True, exist_ok=True)


def _to_summary(rec: Recording) -> RecordingSummary:
    return RecordingSummary(
        id=rec.id,
        label=rec.label,
        status=rec.status,
        started_at=rec.started_at,
        duration_seconds=rec.duration_seconds,
    )


def _to_detail(rec: Recording) -> RecordingDetail:
    return RecordingDetail(
        id=rec.id,
        label=rec.label,
        status=rec.status,
        started_at=rec.started_at,
        duration_seconds=rec.duration_seconds,
        transcript=rec.transcript,
        summary=rec.summary,
    )


@router.post("/start", status_code=201, response_model=RecordingStarted)
async def start_recording(
    body: dict | None = None,
    session: AsyncSession = Depends(get_session),
):
    # Check for an active recording
    result = await session.execute(
        select(Recording).where(Recording.status == "recording")
    )
    if result.scalars().first():
        raise HTTPException(409, "A recording is already in progress")

    label = (body or {}).get("label")
    rec = Recording(id=str(uuid.uuid4()), label=label, status="recording")
    session.add(rec)
    await session.commit()
    await session.refresh(rec)

    return RecordingStarted(
        recording_id=rec.id,
        label=rec.label,
        status=rec.status,
        started_at=rec.started_at,
    )


@router.post("/stop", status_code=202, response_model=RecordingStopped)
async def stop_recording(
    background_tasks: BackgroundTasks,
    recording_id: str = Form(...),
    audio: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        select(Recording).where(
            Recording.id == recording_id, Recording.status == "recording"
        )
    )
    rec = result.scalars().first()
    if rec is None:
        raise HTTPException(404, f"Recording {recording_id} not found or not active")

    # Save audio to a temp file
    suffix = Path(audio.filename or "audio.webm").suffix or ".webm"
    audio_path = AUDIO_TEMP_DIR / f"{recording_id}{suffix}"
    content = await audio.read()
    audio_path.write_bytes(content)

    stopped_at = datetime.now(timezone.utc)
    duration = int((stopped_at - rec.started_at).total_seconds())

    rec.status = "transcribing"
    rec.stopped_at = stopped_at
    rec.duration_seconds = duration
    rec.audio_path = str(audio_path)
    await session.commit()

    background_tasks.add_task(
        asyncio.to_thread, services.transcribe_recording, recording_id, str(audio_path)
    )

    return RecordingStopped(recording_id=recording_id, status="transcribing")


@router.get("", response_model=RecordingList)
async def list_recordings(
    date: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    q = select(Recording).order_by(Recording.started_at.desc())

    if date:
        q = q.where(func.date(Recording.started_at) == date)
    if status:
        q = q.where(Recording.status == status)

    total_result = await session.execute(select(func.count()).select_from(q.subquery()))
    total = total_result.scalar_one()

    result = await session.execute(q.offset(offset).limit(limit))
    items = [_to_summary(r) for r in result.scalars().all()]

    return RecordingList(items=items, total=total, limit=limit, offset=offset)


@router.get("/{recording_id}", response_model=RecordingDetail)
async def get_recording(
    recording_id: str,
    session: AsyncSession = Depends(get_session),
):
    rec = await session.get(Recording, recording_id)
    if rec is None:
        raise HTTPException(404, f"Recording {recording_id} not found")
    return _to_detail(rec)


@router.post("/{recording_id}/summarize", status_code=202, response_model=JobQueued)
async def summarize_recording(
    recording_id: str,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    rec = await session.get(Recording, recording_id)
    if rec is None:
        raise HTTPException(404, f"Recording {recording_id} not found")
    if rec.transcript is None:
        raise HTTPException(
            422,
            f"Recording {recording_id} has no transcript; "
            "transcription must complete before summarization",
        )

    rec.status = "summarizing"
    await session.commit()

    background_tasks.add_task(
        asyncio.to_thread,
        services.summarize_recording,
        recording_id,
        rec.transcript,
    )
    return JobQueued(id=recording_id, status="summarizing")


@router.post("/{recording_id}/retry", status_code=202, response_model=JobQueued)
async def retry_recording(
    recording_id: str,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    rec = await session.get(Recording, recording_id)
    if rec is None:
        raise HTTPException(404, f"Recording {recording_id} not found")
    if rec.status != "failed":
        raise HTTPException(409, f"Recording {recording_id} is not in a failed state")

    if rec.transcript is None:
        # Need to re-run Whisper; audio must still be on disk
        if rec.audio_path is None or not Path(rec.audio_path).exists():
            raise HTTPException(
                409,
                f"Recording {recording_id} failed before transcription and "
                "the audio file is no longer available",
            )
        rec.status = "transcribing"
        await session.commit()
        background_tasks.add_task(
            asyncio.to_thread,
            services.transcribe_recording,
            recording_id,
            rec.audio_path,
        )
        return JobQueued(id=recording_id, status="transcribing")
    else:
        rec.status = "summarizing"
        await session.commit()
        background_tasks.add_task(
            asyncio.to_thread,
            services.summarize_recording,
            recording_id,
            rec.transcript,
        )
        return JobQueued(id=recording_id, status="summarizing")
