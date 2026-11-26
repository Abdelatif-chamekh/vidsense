# VidSense by AlgerixLabs

VidSense lets AI understand a whole video, including what is **said** and what is **shown** (slides, diagrams, formulas, code, medical images). Paste a YouTube link or upload a file, and you get:

- a summary and key points
- chapters you can click to jump to that moment in the video
- study or work notes, which you can download as Markdown
- a section for each field: exam essentials (students), clinical points (medicine), decisions and actions (business)
- "On screen": the key frames with any text read from them
- flashcards and a quiz, where every answer links to its moment
- "Ask": a chat about the video, with timestamps in the answers

The interface is in English. Results can be written in the video's language, English, French or Arabic.

## How it works

There are two engines, and the app picks the best one available:

| Engine | Input | How it sees the video |
|---|---|---|
| **Gemini** | YouTube link or file | Gemini watches the video directly (pictures and sound) in one request. Public YouTube videos only. |
| **Claude** | Uploaded file (YouTube with `ALLOW_YOUTUBE_DOWNLOAD=true`) | **Whisper** transcribes the sound on your machine, **ffmpeg** checks the picture every second and keeps a frame each time it changes, and **Claude** reads the frames and writes the result. |
| Test mode | Anything | Runs the real video steps but writes sample text. Use it to try the app without a key. |

```
video ─┬─ audio ─► Whisper ─► what is SAID (timestamps)
       └─ checked every 1 s, changed frames kept ─► vision model ─► what is SHOWN + on-screen text
                     ▼
         one timeline sorted by time ─► AI writes notes, chapters, quiz…
```

## Run it on Windows

1. Install **Python 3.10+** from https://www.python.org/downloads/ (tick "Add python.exe to PATH").
2. Install **ffmpeg**: open a terminal and run `winget install Gyan.FFmpeg`.
3. Double-click **`run.bat`**. The first run installs everything (a few minutes), creates `.env`, and opens the app in Edge at http://127.0.0.1:8000.
4. Open `.env` in Notepad, paste your key(s), save, and run `run.bat` again:
   - `GEMINI_API_KEY`: from https://aistudio.google.com/apikey
   - `ANTHROPIC_API_KEY`: from https://console.anthropic.com

Without a key, choose **Test mode** in the engine list to see how everything works.

On Linux/macOS use `./run.sh`. With Docker: `docker build -t vidsense . && docker run -p 8000:8000 --env-file .env -v vidsense-data:/data vidsense`.

## Tests

```
pip install -r requirements.txt
python -m pytest -q
```
The tests make a small video with ffmpeg and run the full flow (YouTube link, upload, key frames, video streaming, chat, Markdown export, and the Claude pipeline with a fake AI). They need no key and no internet.

## Things to know before going public

- **YouTube's rules.** Downloading YouTube videos to your server (yt-dlp) breaks YouTube's Terms of Service, so it is off by default. For YouTube links, use the Gemini engine, which reads the link directly. For everything else, users upload their own files.
- **Gemini limits.** Public videos only. The free tier allows about 8 hours of YouTube video per day; the paid tier has no length limit. VidSense asks Gemini for 1 frame per second (`FRAME_INTERVAL`). If a video is too long for one request, it switches by itself to 1 frame every 5 s, then 10 s.
- **Cost.** Every frame and every minute of audio costs tokens. `FRAME_INTERVAL` (default 1 s) sets how often the picture is checked; the Claude engine only sends frames that changed (`CHANGE_THRESHOLD`, `MAX_FRAME_GAP`) and at most `MAX_FRAMES` (default 300).
- **Medicine.** Results are for study. The app shows a "not medical advice" notice, and the prompt forbids adding doses that the video does not state.
- **Whisper.** The first run of the Claude engine downloads the Whisper model (about 500 MB for `small`). Use `medium` or `large-v3` for better Arabic, if your PC is fast enough or has an NVIDIA GPU (`WHISPER_DEVICE=cuda`).
- **Accounts.** There are no user accounts yet: anyone who can open the page sees every analysis. Keep `HOST=127.0.0.1` until you add login, or put it behind your own authentication.

## Project layout

```
app/
  main.py            API routes (FastAPI) and static files
  config.py          settings from .env
  jobs.py            background jobs, saved in data/jobs/<id>/
  prompts.py         result schema, field profiles, prompts
  media.py           ffmpeg / ffprobe / yt-dlp helpers, key-frame detection
  engines/
    gemini_engine.py   Gemini: whole video in one request
    claude_engine.py   Claude: Whisper + key frames + writing
    pipeline.py        shared steps (audio, frames, timeline)
    mock_engine.py     test mode
static/              front-end (HTML, CSS, JavaScript; no build step)
tests/test_app.py    end-to-end tests
```

### API

| Method | Path | Use |
|---|---|---|
| GET | `/api/config` | engines ready on this server, fields, limits |
| POST | `/api/analyze/youtube` | `{url, field, language, engine}` |
| POST | `/api/analyze/file` | multipart: `file`, `field`, `language`, `engine` |
| GET | `/api/jobs` / `/api/jobs/{id}` | list / status and result |
| POST | `/api/jobs/{id}/chat` | `{question}` |
| GET | `/api/jobs/{id}/export.md` | notes as Markdown |
| GET | `/api/jobs/{id}/video`, `/frames/{name}` | stored video and key frames |
| DELETE | `/api/jobs/{id}` | delete an analysis |

`field` is `general`, `student`, `medical` or `business`. `language` is `auto`, `en`, `fr` or `ar`. `engine` is `auto`, `gemini`, `claude` or `mock`.

## Ideas for next steps

- User accounts and a usage limit per user (needed before charging)
- PDF export and an Anki export for the flashcards
- Darija-aware prompts, and Whisper `large-v3` on a GPU server for better Arabic transcripts
- Playlist mode: a whole course in one go
