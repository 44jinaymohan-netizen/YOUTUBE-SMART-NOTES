"""FastAPI application for YouTube Smart Notes."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from app.services.summarizer import generate_notes
from app.services.youtube import (
    TranscriptFetchError,
    YouTubeInputError,
    extract_video_id,
    fetch_transcript,
    fetch_video_metadata,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
ROOT_DIR = BASE_DIR.parent
load_dotenv(ROOT_DIR / ".env")

app = FastAPI(
    title="YouTube Smart Notes",
    description="Turn YouTube videos into structured notes, key points, and study prompts.",
    version="1.0.0",
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class NotesRequest(BaseModel):
    url: str = Field(min_length=5, max_length=500)
    language: str = Field(default="en", min_length=2, max_length=10)
    style: Literal["quick", "detailed", "study"] = "detailed"

    @field_validator("url")
    @classmethod
    def trim_url(cls, value: str) -> str:
        return value.strip()

    @field_validator("language")
    @classmethod
    def trim_language(cls, value: str) -> str:
        return value.strip().lower()


@app.get("/", include_in_schema=False)
async def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health() -> dict[str, object]:
    return {
        "status": "ok",
        "ai_enabled": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "model": os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
    }


@app.post("/api/notes")
async def create_notes(payload: NotesRequest) -> dict[str, object]:
    try:
        video_id = extract_video_id(payload.url)
        snippets, transcript_language, is_generated = await run_in_threadpool(
            fetch_transcript, video_id, payload.language
        )
    except YouTubeInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TranscriptFetchError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    metadata = await fetch_video_metadata(video_id)
    title = metadata.get("title", "YouTube video")
    api_key = os.getenv("GEMINI_API_KEY", "").strip() or None
    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash"

    notes, mode, warning = await generate_notes(
        snippets=snippets,
        title=title,
        style=payload.style,
        api_key=api_key,
        model=model,
    )

    transcript_text = " ".join(str(item["text"]) for item in snippets)
    duration = max(
        (float(item["start"]) + float(item["duration"]) for item in snippets),
        default=0.0,
    )

    return {
        "video": {
            "id": video_id,
            "title": title,
            "author": metadata.get("author", "YouTube creator"),
            "thumbnail": metadata.get("thumbnail"),
            "url": metadata.get("url"),
            "duration_seconds": round(duration),
        },
        "notes": notes,
        "transcript": snippets,
        "stats": {
            "word_count": len(transcript_text.split()),
            "snippet_count": len(snippets),
            "language": transcript_language,
            "auto_generated": is_generated,
            "was_clipped_for_ai": len(transcript_text) > 90_000,
        },
        "mode": mode,
        "warning": warning,
    }
