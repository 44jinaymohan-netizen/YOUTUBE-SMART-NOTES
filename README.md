# YouTube Smart Notes

Turn a YouTube video into structured notes: a summary, key points, takeaways, chapter markers, keywords, and study questions.

## Features

- Paste standard YouTube, youtu.be, Shorts, embed, and live replay URLs.
- Extract available captions with their timestamps.
- Generate structured notes with Google Gemini (optional).
- Use a local extractive summarizer when no Gemini key is configured.
- Choose Quick recap, Detailed, or Study mode.
- Jump to a timestamp in the source video.
- Read the transcript, copy notes, or download Markdown.
- Responsive dark interface.

## Requirements

- Python 3.11+
- Internet access for YouTube captions and optional Gemini requests.
- A Google AI Studio API key only for Gemini-generated notes.

## Run locally

### 1. Clone the repository

```bash
git clone https://github.com/44jinaymohan-netizen/YOUTUBE-SMART-NOTES.git
cd YOUTUBE-SMART-NOTES
```

### 2. Create and activate a virtual environment

**Windows PowerShell**
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure Gemini (optional)

Copy `.env.example` to `.env`, then add your Google AI Studio key:

```env
GEMINI_API_KEY=your_google_ai_studio_key
GEMINI_MODEL=gemini-3.8-flash
```

Keep `.env` private. It is excluded by `.gitignore`. Without a key, local notes mode is used.

### 5. Start the app

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. Interactive API documentation is at http://127.0.0.1:8000/docs.

Stop the server with Ctrl+C.

## Run tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

## How it works

1. The backend validates the YouTube URL and extracts its video ID.
2. It retrieves public video metadata and available captions.
3. Captions become timestamped transcript segments.
4. When configured, Gemini creates structured notes. Otherwise, a local extractive summarizer ranks transcript sentences and keywords.
5. The browser displays the notes and timestamp navigation and lets you export Markdown.

## Limitations

- **Captions are required.** This app does not perform speech-to-text transcription from video audio. Videos with disabled, missing, private, age-restricted, or otherwise inaccessible captions may not work.
- **YouTube access can vary.** YouTube may rate-limit or block transcript requests, especially from cloud-hosted IP addresses. Local use is generally a better starting point.
- **AI output should be reviewed.** Generated notes can omit nuance or misinterpret a transcript. Check the source video for context and exact wording.
- **Long transcripts are bounded.** At most the first 90,000 transcript characters are sent to Gemini.
- **No video/audio is downloaded.** The app retrieves captions and public metadata only.

## Privacy and security

- The Gemini key stays on the backend in `.env`; it is never sent to browser JavaScript.
- The app does not include user accounts, analytics, a database, or persistent transcript storage.
- Do not commit secrets, access tokens, or private configuration files.
- Before exposing a public deployment, add rate limiting and abuse protection to protect your Gemini quota.

## License

Released under the [MIT License](LICENSE).
