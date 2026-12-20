import pytest

from app.services.youtube import YouTubeInputError, extract_video_id


@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://youtu.be/dQw4w9WgXcQ?t=4", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/embed/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ],
)
def test_extract_video_id(url, expected):
    assert extract_video_id(url) == expected


def test_rejects_non_youtube_urls():
    with pytest.raises(YouTubeInputError):
        extract_video_id("https://example.com/watch?v=dQw4w9WgXcQ")


def test_rejects_malformed_video_id():
    with pytest.raises(YouTubeInputError):
        extract_video_id("https://youtu.be/short")
