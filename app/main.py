import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.database import engine
from app.models import Base
from app.routers import recordings, journal
from app import services
from app.schemas import HealthStatus

log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables (idempotent; Alembic handles migrations in production)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Warm up Whisper in a thread so the first request isn't slow
    log.info("Warming up Whisper model...")
    try:
        await asyncio.to_thread(services.check_whisper)
        log.info("Whisper model ready")
    except Exception:
        log.warning("Whisper warm-up failed; will retry on first request")

    yield

    await engine.dispose()


app = FastAPI(
    title="Local Conversation Summarizer & Journal",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(recordings.router)
app.include_router(journal.router)


@app.get("/health", response_model=HealthStatus, tags=["system"])
async def health():
    whisper_ok = await asyncio.to_thread(services.check_whisper)
    ollama_ok = await asyncio.to_thread(services.check_ollama)
    return HealthStatus(
        whisper="ok" if whisper_ok else "unavailable",
        ollama="ok" if ollama_ok else "unavailable",
    )


# Serve the SPA
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(str(STATIC_DIR / "index.html"))
