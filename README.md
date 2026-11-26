<div align="center">

# VidSense

### Turn any video into SOPs, notes, course packs and AI datasets, with Claude.

Claude watches the **whole** video, both what is **said** and what is **shown** on screen. You get finished documents where every fact links back to its timestamp.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Claude%20%7C%20Codex%20%7C%20Cursor-2346A0)
![No API key](https://img.shields.io/badge/API%20key-not%20needed-0F8A6A)

<img src="assets/demo.gif" alt="VidSense demo: a tutorial video becomes a step-by-step procedure" width="360">

</div>

---

## What you get

Give Claude a video file or a YouTube link and ask for what you need:

| Ask | You get |
|---|---|
| *"Make the step-by-step procedure"* | An **SOP** with prerequisites, steps, exact commands and settings **read from the screen**, checks, troubleshooting, and **gaps flagged, never invented** |
| *"Summarize it"* | A 3-line, executive (one page) or chapter-by-chapter summary |
| *"Professional notes"* | Course notes, Cornell notes, meeting minutes, talk notes or technical notes, chosen from the video type |
| *"What are the action items?"* | Owner / deadline / priority table, plus CSV for Planner, Trello or Excel |
| *"Make a presentation"* | A slide outline with speaker notes, reusing the video's own diagrams |
| *"Flashcards and a quiz"* | Flashcards (+ **Anki** export), quiz with answers, exam questions |
| *"Data for my AI"* | **RAG chunks**, **evaluation sets** with evidence timestamps, **fine-tuning** data, validated and split by chapter with no train/test leakage |

See a real run in [`examples/demoerp-install`](examples/demoerp-install): a 90-second tutorial turned into an SOP, summary, RAG chunks and a Q&A dataset.

## Why VidSense

Tools like [claude-video](https://github.com/bradautomates/claude-video) (`/watch`) gave Claude the ability to *see* videos: frames + transcript, then you ask questions. VidSense starts there and goes further, to **deliverables you can use as-is**:

- **Built for real work**: IT procedures, onboarding, lectures, meetings, conference talks.
- **Analyze once, reuse forever**: each video becomes a saved *video record* in your local library. Ask for slides next week without processing it again.
- **Sees what changes**: the picture is checked every second, and a frame is kept only when the screen changes (new slide, new line of code), plus at least one every 20 s. You get every detail without paying for duplicate frames.
- **No API key needed**: Claude reads the frames itself; speech comes from YouTube captions, your subtitles, or **local Whisper** (free, installed only if you agree).
- **Honest by design**: timestamps on every fact, a *Limitations* section, commands marked "check before running", medical outputs marked "for study only".

## Install

| Where you use Claude | How |
|---|---|
| **Claude Code** (terminal) | `/plugin marketplace add Abdelatif-chamekh/vidsense`, then `/plugin install vidsense@vidsense` |
| **Claude desktop app / Claude Code in VS Code** | Plugins → Add marketplace → `Abdelatif-chamekh/vidsense` → install **vidsense** |
| **claude.ai** (web) | Download **`vidsense.skill`** from [Releases](../../releases/latest), then go to Settings → Capabilities → Skills → upload |
| **Codex, Cursor, Copilot, Gemini CLI and other agents** | `npx skills add Abdelatif-chamekh/vidsense --skill vidsense` |

**Requirements:** Python 3.9+ and [ffmpeg](https://ffmpeg.org/download.html) (`winget install Gyan.FFmpeg` · `brew install ffmpeg` · `apt install ffmpeg`). Optional: Pillow (contact sheets), faster-whisper (speech), yt-dlp (YouTube).

> **On claude.ai** the skill runs in Claude's cloud sandbox: upload the video file and paste the YouTube transcript ("…more" → "Show transcript"). YouTube links, Whisper and the saved library need Claude on your own computer (Claude Code or the desktop app).

## Quick start

```text
Analyze tutorial.mp4 with VidSense and make the step-by-step procedure.
Summarize this lecture, then give me flashcards and a 10-question quiz.
Turn this meeting recording into minutes with an action-item table.
Make a RAG dataset and an evaluation set from our onboarding video (it's our own video).
```

## How it works

```
video ─┬─ audio ─► captions / subtitles / local Whisper ─► what is SAID   [mm:ss]
       └─ picture checked every 1 s ─► keep changed frames ─► contact sheets ─► Claude reads them ─► what is SHOWN
                                   ▼
            record.json + timeline.txt   (saved once in Documents/VidSense/<date>_<title>/)
                                   ▼
     summary · notes · SOP · action items · slides · flashcards · quiz · RAG · eval · fine-tuning
```

The helper script (`skills/vidsense/scripts/vidsense_tool.py`, standard library only) prepares the evidence and validates datasets. The writing guides for each output are in [`skills/vidsense/references/`](skills/vidsense/references).

## VidSense Studio (optional)

Don't use Claude? [`app/`](app) is a local web app with its own interface (video player, clickable timestamps, quiz, chat), powered by a **free Gemini API key**. On Windows, double-click `app/setup.bat`.

## Responsible use

- Downloading YouTube videos is for **personal study** only; YouTube's terms forbid redistributing them. Downloaded videos are deleted after analysis by default.
- **Datasets:** use your own, your company's or openly licensed (Creative Commons) videos. Every row records its `source` and `license`; personal data is kept out.
- Medical outputs are for study, not medical advice. Commands read from a video may contain errors: check them before running.

## Roadmap

- [ ] PDF / DOCX export of SOPs and notes
- [ ] Playlist mode: a whole course in one pass
- [ ] Better Arabic and Darija transcription presets
- [ ] More example runs (lecture, meeting, conference talk)

Contributions welcome: open an issue with a video type VidSense handles badly, and what you expected.

## License

MIT © 2026 [AlgerixLabs](https://www.algerixlabs.com). If VidSense saves you time, a ⭐ helps others find it.
