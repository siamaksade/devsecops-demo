import asyncio
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models import JournalEntry
from app.schemas import (
    JobQueued,
    JournalEntryDetail,
    JournalEntryList,
    JournalEntrySummary,
)
from app import services

router = APIRouter(prefix="/journal/entries", tags=["journal"])

PREVIEW_LEN = 200


def _to_summary(e: JournalEntry) -> JournalEntrySummary:
    preview = e.content[:PREVIEW_LEN] if e.content else None
    return JournalEntrySummary(
        id=e.id,
        date=e.date,
        content_preview=preview,
        summary=e.summary,
        status=e.status,
        created_at=e.created_at,
    )


def _to_detail(e: JournalEntry) -> JournalEntryDetail:
    return JournalEntryDetail(
        id=e.id,
        date=e.date,
        content=e.content,
        summary=e.summary,
        status=e.status,
        created_at=e.created_at,
        updated_at=e.updated_at,
    )


class CreateBody(BaseModel):
    date: str
    content: str


class PatchBody(BaseModel):
    content: str


@router.get("", response_model=JournalEntryList)
async def list_entries(
    limit: int = 30,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    q = select(JournalEntry).order_by(JournalEntry.date.desc())
    total_result = await session.execute(select(func.count()).select_from(q.subquery()))
    total = total_result.scalar_one()
    result = await session.execute(q.offset(offset).limit(limit))
    items = [_to_summary(e) for e in result.scalars().all()]
    return JournalEntryList(items=items, total=total, limit=limit, offset=offset)


@router.post("", status_code=201, response_model=JournalEntryDetail)
async def create_entry(
    body: CreateBody,
    session: AsyncSession = Depends(get_session),
):
    entry = JournalEntry(
        id=str(uuid.uuid4()),
        date=body.date,
        content=body.content,
        status="draft",
    )
    session.add(entry)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, f"A journal entry for {body.date} already exists")
    await session.refresh(entry)
    return _to_detail(entry)


@router.get("/{date}", response_model=JournalEntryDetail)
async def get_entry(date: str, session: AsyncSession = Depends(get_session)):
    result = await session.execute(
        select(JournalEntry).where(JournalEntry.date == date)
    )
    entry = result.scalars().first()
    if entry is None:
        raise HTTPException(404, f"No journal entry found for {date}")
    return _to_detail(entry)


@router.patch("/{date}", response_model=JournalEntryDetail)
async def update_entry(
    date: str,
    body: PatchBody,
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        select(JournalEntry).where(JournalEntry.date == date)
    )
    entry = result.scalars().first()
    if entry is None:
        raise HTTPException(404, f"No journal entry found for {date}")

    entry.content = body.content
    entry.summary = None
    entry.status = "draft"
    entry.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(entry)
    return _to_detail(entry)


@router.post("/{date}/summarize", status_code=202, response_model=JobQueued)
async def summarize_entry(
    date: str,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        select(JournalEntry).where(JournalEntry.date == date)
    )
    entry = result.scalars().first()
    if entry is None:
        raise HTTPException(404, f"No journal entry found for {date}")

    entry.status = "summarizing"
    await session.commit()

    background_tasks.add_task(
        asyncio.to_thread,
        services.summarize_journal,
        entry.id,
        entry.content,
    )
    return JobQueued(id=entry.id, status="summarizing")
