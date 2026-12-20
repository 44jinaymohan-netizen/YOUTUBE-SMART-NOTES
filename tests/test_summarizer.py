import asyncio

from app.services.summarizer import generate_notes


def test_local_notes_fallback_generates_structured_sections():
    snippets = [
        {"text": "Learning consistently is more effective than studying everything at the last minute.", "start": 0.0, "duration": 5.0},
        {"text": "A useful learning system breaks large goals into small daily actions.", "start": 6.0, "duration": 5.0},
        {"text": "Reviewing information over time helps move it into long term memory.", "start": 301.0, "duration": 5.0},
    ]
    notes, mode, warning = asyncio.run(
        generate_notes(snippets, "How to Learn", "study", None, "gemini-3.8-flash")
    )
    assert mode == "Local Notes"
    assert warning is None
    assert notes["summary"]
    assert notes["key_points"]
    assert notes["chapters"]
    assert notes["study_questions"]
