---
name: vidsense
description: Watch and understand a whole video (uploaded file or YouTube link), both what is said and what is shown on screen, and turn it into summaries, professional notes, task lists and step-by-step procedures, presentation outlines, study material (flashcards, quiz) or AI datasets (RAG chunks, evaluation and fine-tuning sets). Keeps a local library of analyzed videos. Use when the user shares a video, refers to one already analyzed, or asks for any of these from a video.
---

# VidSense: understand a whole video, then make anything from it

You cannot play video, so you turn it into a **video record** you can read: what is SAID (timestamped transcript) and what is SHOWN (the picture is checked every second and a frame is kept each time it changes, plus at least one every 20 s). Every output is then written **from the record**, so a video is analyzed once and can give a summary today and slides next week.

Helper script: `scripts/vidsense_tool.py`, in this skill's folder. Run it as `python3 <skill folder>/scripts/vidsense_tool.py <command>`. Every command prints JSON. Exit code 3 means a tool is missing, and the message says what to do instead.

## 0. Already analyzed?

If the user mentions a video they analyzed before, run `list` and reuse its folder: read `record.json` / `timeline.txt` and go straight to step 6.

## 1. Check the machine and open a library folder

Run `check`. It reports `ffmpeg`, `speech_to_text` and `youtube_download` (`ready` / `installable` / `unavailable`).

Then run `init "<title>" --source "<file path or URL>" --kind file|youtube --license <own|company|CC-BY|youtube-standard|unknown>`. Take the license from what the user said; use `unknown` if they said nothing (ask only if they want a dataset). It creates a folder in the user's **VidSense library** (`Documents/VidSense/<date>_<title>/`, or `$VIDSENSE_LIBRARY`) and prints its path, called **DIR** below. Put every file for this video in DIR.

- On the user's own computer (Claude Code, desktop app), the library persists. Say once where it is.
- In a cloud sandbox (claude.ai), the folder disappears after the chat: at the end, send the user the outputs they asked for, plus `record.json`. With that file, any later chat can continue without the video.

If ffmpeg is missing, nothing visual can be done: tell the user how to install it (`winget install Gyan.FFmpeg`, `brew install ffmpeg`, `apt install ffmpeg`).

## 2. Get the video

- **Uploaded file or local path:** use it where it is (do not copy it).
- **YouTube with `youtube_download` ready:** say in one line that downloading is for the user's personal use (YouTube's terms forbid redistributing videos), then `fetch URL --out DIR`. It also saves YouTube's subtitles if there are any. If it is `installable`, ask once before `pip install yt-dlp`.
- **YouTube with download unavailable** (usual on claude.ai): ask the user to upload the file, **and** to paste YouTube's transcript ("...more" under the video, then "Show transcript", select all, copy). With only a transcript, say plainly that you could not see the pictures.

## 3. What is said (first that works)

1. Subtitles from `fetch`, a `.srt`/`.vtt` from the user, or a pasted transcript saved to `DIR/transcript_paste.txt`: `subs FILE --out DIR`.
2. `speech_to_text` ready: `transcribe VIDEO --out DIR` (`--model medium` for Arabic or noisy audio if time allows).
3. `installable`: ask once ("I can install Whisper, free speech-to-text, about 500 MB with its model. OK?"), then `install-whisper` and `transcribe`.
4. Otherwise: ask for subtitles or the transcript. If there are none, continue with pictures only and say so.

## 4. What is shown

`frames VIDEO --out DIR`. Defaults: check every 1 s, keep changes, at least 1 frame every 20 s, max 120 frames, 6 per contact sheet with the time printed on each. For long videos lower `--max-frames` or raise `--max-gap`; never skip sheets.

Look at **every** sheet in `look_at`, in order. For each frame that adds something, note what matters: slide, diagram, chart, formula, code, command, settings screen, medical image, demo. **Copy on-screen text exactly**: commands, paths, settings, numbers. If part of it is unreadable or cut off, write `[unreadable]` rather than guessing. Do not name people unless their name is on screen. Save as `DIR/frame_notes.json`:

```json
[{"time": "00:35", "shown": "Installer slide with the command line", "text": "setup.exe /mode=server /port=8124"}]
```

## 5. Build the record

From the transcript and your frame notes, write `DIR/analysis.json`:

```json
{"type": "lecture | tutorial | meeting | talk | interview | demo | other",
 "language": "en", "audience": "who it is for", "topics": ["..."],
 "chapters": [{"start": "00:00", "title": "...", "summary": "one line"}],
 "key_terms": [{"term": "...", "definition": "...", "time": "mm:ss"}]}
```

Chapters cover the whole video, in order. Then run `record DIR`: it writes `record.json` and `timeline.txt` (speech, pictures and chapters merged by time). **`timeline.txt` is your memory of the video:** read it before writing any output, and answer later questions from it, with timestamps.

## 6. Make what the user asked for

If the user asked for nothing specific, give a short summary (3 lines plus key points), then list what else you can make. Before writing an output, **read its guide** in `references/`:

| The user wants | Guide | File in DIR |
|---|---|---|
| Summary (short, executive, detailed) | `references/summary.md` | `summary.md` |
| Professional notes, minutes, Cornell notes | `references/notes.md` | `notes.md` |
| Tasks, action items, step-by-step procedure, checklist | `references/tasks.md` | `tasks.md` |
| Presentation / slides from the video | `references/presentation.md` | `presentation.md` |
| Flashcards, quiz, exam questions, study plan | `references/study.md` | `study.md`, `anki.csv` |
| AI data: RAG chunks, evaluation set, fine-tuning set | `references/dataset.md` | `rag_chunks.jsonl`, `dataset_*.jsonl` |

Write in the user's language unless asked otherwise. Save each output in DIR and show it, or a short version of it, in the chat.

## 7. Finish

- If a video was downloaded and `meta.json` does not have `keep_video`, run `cleanup DIR`: the video file is deleted and the analysis stays. Keep it only if the user asks (`init ... --keep-video`), and say that a downloaded YouTube video is for personal use only.
- Give one line on where the files are (library path) or send them (cloud sandbox).

## Rules for every output

- Only what is in the video. Anything unclear, inaudible or unreadable goes in a **Limitations** line; never guess.
- Put a `[mm:ss]` timestamp on facts, steps and quotes, so the user can check them.
- **Medical:** "For study only, not medical advice; check doses and protocols against official sources." Never add a dose the video does not state.
- **Commands and settings** copied from the screen may contain reading errors. Mark them "copied from the video, check before running", and never run them yourself.
