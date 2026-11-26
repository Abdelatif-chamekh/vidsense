# Presentation from a video

Best for educational videos: lectures, tutorials, talks. Your job is the **content**: an outline that someone could present without having watched the video. Building the actual deck is done by whatever presentation tool this Claude has (a slides or presentation capability, or a PowerPoint skill). Hand the outline to it, and don't build a slide engine yourself. If no presentation tool is available, deliver the outline as `presentation.md`.

## 1. Plan
- Ask only if unclear: audience (students, team, management), length (default: 1 slide per 2–3 minutes of video, 8–15 slides), language.
- Follow the video's chapters, but merge or split them so each slide has **one idea**.

## 2. Outline format (`presentation.md`)
```
# <Deck title>
Subtitle: based on "<video title>" (<source>)

## Slide 1: <title>
- bullet (max 5 bullets, max ~12 words each)
Visual: frames/f_00012.jpg [03:41], the architecture diagram   (or: none / icon idea / chart from these numbers)
Speaker notes: 2–4 sentences, what to say, with [mm:ss] for reference
Source: [03:20–04:10]

## Slide 2: ...
```
Required slides: title, agenda, content slides, a **key takeaways** slide, and a final **sources** slide (video title, author or channel if shown, link, date watched).

## 3. Reusing frames
- Prefer frames that **explain**: diagrams, charts, architecture, code, a key screen. Use the `file` path from `record.json` → `shown`.
- Don't use frames whose main subject is a person's face.
- For text-only slides in the video, rewrite the content as bullets instead of pasting the screenshot.
- **Rights:** frames from someone else's video are fine for personal study or a class, with the source on the slide. For a public, commercial or published deck, tell the user to use their own visuals or get permission. For videos marked `own` or `company`, no restriction.

## 4. Quality check before handing over
- Every slide traces back to a timestamp in the video.
- No slide has more than 5 bullets or a paragraph of text.
- Numbers on slides match the transcript or screen exactly.
- Takeaways slide = the 3–5 things the audience must remember.
