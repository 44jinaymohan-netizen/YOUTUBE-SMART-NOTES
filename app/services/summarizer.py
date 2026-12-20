"""Gemini-powered notes with a deterministic local fallback."""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

import httpx

STOP_WORDS = {
    "a", "about", "above", "after", "again", "against", "all", "also", "am", "an", "and",
    "any", "are", "as", "at", "be", "because", "been", "before", "being", "below", "between",
    "both", "but", "by", "can", "could", "did", "do", "does", "doing", "down", "during", "each",
    "few", "for", "from", "further", "get", "got", "had", "has", "have", "having", "he", "her",
    "here", "hers", "herself", "him", "himself", "his", "how", "i", "if", "in", "into", "is",
    "it", "its", "itself", "just", "may", "me", "might", "more", "most", "my", "myself", "no",
    "nor", "not", "now", "of", "off", "on", "once", "only", "or", "other", "our", "ours",
    "ourselves", "out", "over", "own", "same", "she", "should", "so", "some", "such", "than",
    "that", "the", "their", "theirs", "them", "themselves", "then", "there", "these", "they",
    "this", "those", "through", "to", "too", "under", "until", "up", "very", "was", "we", "were",
    "what", "when", "where", "which", "while", "who", "whom", "why", "will", "with", "would",
    "you", "your", "yours", "yourself", "yourselves", "okay", "yeah", "like", "actually",
}


class GeminiError(RuntimeError):
    """Raised when the configured Gemini endpoint cannot produce notes."""


def _split_sentences(text: str) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    pieces = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", cleaned)
    return [piece.strip() for piece in pieces if len(piece.strip()) > 35]


def _sentence_score(sentence: str, frequencies: Counter[str]) -> float:
    words = re.findall(r"[A-Za-z][A-Za-z'-]{2,}", sentence.lower())
    useful = [word for word in words if word not in STOP_WORDS]
    if not useful:
        return 0.0
    score = sum(frequencies[word] for word in useful) / len(useful)
    # Penalize very long sentences and tiny fragments; prefer concise statements.
    length_penalty = 1.0 if len(useful) <= 32 else 32 / len(useful)
    return score * length_penalty


def _local_notes(
    snippets: list[dict[str, Any]], transcript_text: str, style: str
) -> dict[str, Any]:
    sentences = _split_sentences(transcript_text)
    if not sentences:
        sentences = [part.strip() for part in re.split(r"\s+", transcript_text) if len(part.strip()) > 35]

    tokens = [
        word
        for word in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", transcript_text.lower())
        if word not in STOP_WORDS
    ]
    frequencies = Counter(tokens)
    ranked = sorted(
        enumerate(sentences),
        key=lambda pair: _sentence_score(pair[1], frequencies) / (1 + pair[0] * 0.0005),
        reverse=True,
    )

    summary_count = 3 if style == "quick" else 5
    point_count = 5 if style == "quick" else 8
    selected_summary = [sentence for _, sentence in ranked[:summary_count]]
    selected_points = [sentence for _, sentence in ranked[:point_count]]

    # Keep local notes in the original speaking order so they read naturally.
    selected_summary = sorted(selected_summary, key=lambda item: sentences.index(item))
    selected_points = sorted(selected_points, key=lambda item: sentences.index(item))

    chapters: list[dict[str, str]] = []
    if snippets:
        last_time = max(float(item.get("start", 0)) for item in snippets)
        bucket_count = min(6, max(1, int(last_time // 300) + 1))
        bucket_size = max(1.0, (last_time + 1) / bucket_count)
        buckets: list[list[dict[str, Any]]] = [[] for _ in range(bucket_count)]
        for item in snippets:
            index = min(bucket_count - 1, int(float(item.get("start", 0)) / bucket_size))
            buckets[index].append(item)
        for bucket in buckets:
            if not bucket:
                continue
            start = float(bucket[0].get("start", 0))
            text = " ".join(str(item.get("text", "")) for item in bucket)
            candidates = _split_sentences(text)
            title = candidates[0] if candidates else text[:90]
            title = re.sub(r"\s+", " ", title).strip()
            if len(title) > 78:
                title = title[:75].rsplit(" ", 1)[0] + "…"
            chapters.append({"time": _format_time(start), "title": title or "Key section"})

    keywords = [word for word, _ in frequencies.most_common(8)]
    questions = [f"How does the video explain {word}?" for word in keywords[:4]] if style == "study" else []

    return {
        "summary": " ".join(selected_summary) or "A transcript was found, but there was not enough sentence structure to create a summary.",
        "key_points": selected_points,
        "takeaways": selected_points[:4],
        "chapters": chapters,
        "action_items": [],
        "study_questions": questions,
        "keywords": keywords,
    }


def _format_time(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _extract_json(text: str) -> dict[str, Any]:
    candidate = text.strip()
    candidate = re.sub(r"^```(?:json)?\s*", "", candidate, flags=re.IGNORECASE)
    candidate = re.sub(r"\s*```$", "", candidate)
    start, end = candidate.find("{"), candidate.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Gemini did not return a JSON object")
    parsed = json.loads(candidate[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Gemini returned an unexpected response")
    return parsed


def _normalise_notes(data: dict[str, Any]) -> dict[str, Any]:
    def clean_list(value: Any, limit: int = 12) -> list[str]:
        if not isinstance(value, list):
            return []
        return [str(item).strip() for item in value if str(item).strip()][:limit]

    chapters: list[dict[str, str]] = []
    raw_chapters = data.get("chapters", [])
    if isinstance(raw_chapters, list):
        for item in raw_chapters[:12]:
            if isinstance(item, dict):
                title = str(item.get("title", "Key section")).strip()
                time = str(item.get("time", "00:00")).strip()
                if title:
                    chapters.append({"time": time, "title": title})

    return {
        "summary": str(data.get("summary", "")).strip(),
        "key_points": clean_list(data.get("key_points")),
        "takeaways": clean_list(data.get("takeaways")),
        "chapters": chapters,
        "action_items": clean_list(data.get("action_items")),
        "study_questions": clean_list(data.get("study_questions")),
        "keywords": clean_list(data.get("keywords"), 15),
    }


async def _gemini_notes(
    transcript_text: str,
    title: str,
    style: str,
    api_key: str,
    model: str,
) -> dict[str, Any]:
    # Keep requests bounded to avoid unexpectedly large prompts/costs.
    clipped = transcript_text[:90_000]
    style_guidance = {
        "quick": "Be concise. Return a short overview and 4-5 key points.",
        "detailed": "Be thorough. Capture important explanations, examples, and conclusions.",
        "study": "Create revision notes. Include useful takeaways and 3-5 study questions.",
    }.get(style, "Be clear and useful.")

    prompt = f"""You are YouTube Smart Notes, an accurate learning assistant.
Create structured notes from the transcript below. Do not invent details that are not in the transcript.
Video title: {title}
Style: {style}. {style_guidance}

Return ONLY valid JSON with exactly these keys:
- summary: string, 2-6 sentences
- key_points: array of 4-10 concise strings
- takeaways: array of 3-6 concise strings
- chapters: array of objects {{"time":"MM:SS or HH:MM:SS","title":"short section title"}}; infer approximate timestamps from transcript markers if possible, otherwise return []
- action_items: array of strings; only include real actions mentioned or implied
- study_questions: array of strings; for study style include 3-5 questions, otherwise []
- keywords: array of 5-10 short topic keywords

Transcript (timestamps are in square brackets):
{clipped}
"""

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.25,
            "responseMimeType": "application/json",
        },
    }

    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
            )
            response.raise_for_status()
            body = response.json()
        text_parts = body["candidates"][0]["content"]["parts"]
        response_text = "\n".join(str(part.get("text", "")) for part in text_parts)
        return _normalise_notes(_extract_json(response_text))
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise GeminiError(f"Gemini could not generate notes: {exc}") from exc


async def generate_notes(
    snippets: list[dict[str, Any]],
    title: str,
    style: str,
    api_key: str | None,
    model: str,
) -> tuple[dict[str, Any], str, str | None]:
    """Return (notes, mode, warning)."""
    transcript_text = "\n".join(
        f"[{_format_time(float(item.get('start', 0)))}] {item.get('text', '')}" for item in snippets
    )

    if api_key:
        try:
            notes = await _gemini_notes(transcript_text, title, style, api_key, model)
            if not notes["summary"]:
                raise GeminiError("Gemini returned an empty summary")
            return notes, "Gemini AI", None
        except GeminiError as exc:
            notes = _local_notes(snippets, transcript_text, style)
            return notes, "Local fallback", str(exc)

    return _local_notes(snippets, transcript_text, style), "Local notes", None
