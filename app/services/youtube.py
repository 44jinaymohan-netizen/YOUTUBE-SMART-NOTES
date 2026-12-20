"""YouTube URL parsing, metadata lookup, and transcript extraction."""

from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
TAG_RE = re.compile(r"<[^>]+>")


class YouTubeInputError(ValueError):
    """Raised when the supplied URL is not a supported YouTube video URL."""


class TranscriptFetchError(RuntimeError):
    """Raised when YouTube does not provide a transcript for a video."""


def extract_video_id(url: str) -> str:
    """Extract and validate an 11-character YouTube video ID."""
    candidate = (url or "").strip()
    if not candidate:
        raise YouTubeInputError("Paste a YouTube video URL to continue.")

    # Accept a bare video ID as a convenience, but validate it strictly.
    if VIDEO_ID_RE.fullmatch(candidate):
        return candidate

    parsed = urlparse(candidate if "://" in candidate else f"https://{candidate}")
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path_parts = [part for part in parsed.path.split("/") if part]

    if host == "youtu.be":
        video_id = path_parts[0] if path_parts else ""
    elif host in {"youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com"}:
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        elif len(path_parts) >= 2 and path_parts[0] in {"shorts", "embed", "live", "v"}:
            video_id = path_parts[1]
        else:
            video_id = ""
    else:
        video_id = ""

    if not VIDEO_ID_RE.fullmatch(video_id):
        raise YouTubeInputError(
            "That link does not look like a YouTube video. Use a youtube.com/watch, "
            "youtu.be, /shorts/, /live/, or /embed/ URL."
        )
    return video_id


async def fetch_video_metadata(video_id: str) -> dict[str, str]:
    """Fetch public title/author metadata; use safe fallbacks if oEmbed fails."""
    metadata = {
        "title": "YouTube video",
        "author": "YouTube creator",
        "thumbnail": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        "url": f"https://www.youtube.com/watch?v={video_id}",
    }

    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            response = await client.get(
                "https://www.youtube.com/oembed",
                params={"url": metadata["url"], "format": "json"},
            )
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
            metadata["title"] = str(payload.get("title") or metadata["title"])
            metadata["author"] = str(payload.get("author_name") or metadata["author"])
            metadata["thumbnail"] = str(payload.get("thumbnail_url") or metadata["thumbnail"])
    except (httpx.HTTPError, ValueError, TypeError):
        # The transcript endpoint is the source of truth for whether notes can be made.
        pass

    return metadata


def fetch_transcript(video_id: str, language: str = "en") -> tuple[list[dict[str, Any]], str, bool]:
    """Fetch timestamped transcript snippets.

    Returns (snippets, language_name, is_auto_generated).
    """
    language = (language or "en").strip().lower()
    if not re.fullmatch(r"[a-z]{2,3}(?:-[a-z0-9]{2,8})?", language):
        raise YouTubeInputError("Use a language code such as en, hi, ml, or ta.")

    language_candidates = [language]
    if language != "en":
        language_candidates.append("en")

    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        fetched = YouTubeTranscriptApi().fetch(video_id, languages=language_candidates)
        raw_snippets = fetched.to_raw_data()
        snippets: list[dict[str, Any]] = []

        for item in raw_snippets:
            raw_text = str(item.get("text", ""))
            clean_text = html.unescape(TAG_RE.sub("", raw_text)).strip()
            if not clean_text:
                continue
            snippets.append(
                {
                    "text": clean_text,
                    "start": round(float(item.get("start", 0.0)), 2),
                    "duration": round(float(item.get("duration", 0.0)), 2),
                }
            )

        if not snippets:
            raise TranscriptFetchError("YouTube returned an empty transcript for this video.")

        return snippets, str(getattr(fetched, "language", language)), bool(
            getattr(fetched, "is_generated", False)
        )
    except TranscriptFetchError:
        raise
    except ImportError as exc:
        raise TranscriptFetchError(
            "The transcript library is not installed. Run: pip install -r requirements.txt"
        ) from exc
    except Exception as exc:  # Library exceptions can vary by YouTube response/version.
        error_name = type(exc).__name__
        details = {
            "TranscriptsDisabled": "This video has captions disabled.",
            "NoTranscriptFound": "No transcript was found in the selected language or English.",
            "VideoUnavailable": "This video is unavailable, private, or restricted.",
            "RequestBlocked": "YouTube blocked the transcript request from this server.",
            "IpBlocked": "YouTube blocked the server IP from requesting transcripts.",
            "TooManyRequests": "YouTube rate-limited transcript requests. Try again later.",
        }
        message = details.get(error_name)
        if not message:
            message = "The transcript could not be retrieved. The video may not expose captions."
        if error_name in {"RequestBlocked", "IpBlocked"}:
            message += " This can happen on cloud-hosted servers; try running the app locally."
        raise TranscriptFetchError(message) from exc