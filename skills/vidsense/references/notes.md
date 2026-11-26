# Professional notes

Choose the style from `analysis.json` → `type`, unless the user asks for another.

| Video type | Style |
|---|---|
| lecture, course | **Course notes** (default) or **Cornell notes** if asked |
| meeting, interview, panel | **Minutes** |
| talk, conference, webinar | **Talk notes** |
| tutorial, demo | **Technical notes** (and offer the procedure from `tasks.md`) |

Always start with a header:
```
# <Title>
Source: <title / link> · Duration: <hh:mm:ss> · Type: <type> · Notes made: <date>
```

## Course notes
- `##` per chapter, `###` per sub-topic.
- **Definitions** in bold, then the definition as taught.
- Formulas written out in plain text (`E = m·c²`), with what each symbol means.
- Worked examples kept step by step.
- Information **only shown on screen** (slides, diagrams, tables) is included, described in words. Rebuild a table if one was shown.
- End with **Key takeaways** (5–8 bullets) and **Limitations**.

## Cornell notes
For each chapter, a two-column table:
| Cue / question | Notes |
|---|---|
| What is X? | definition… [mm:ss] |
Then a 3–4 sentence **Summary** under each chapter.

## Minutes (meetings)
```
## Participants   (roles only, or names if shown on screen or said by the person)
## Agenda / topics
## Discussion     (per topic: positions, arguments, [mm:ss])
## Decisions      (numbered, each with [mm:ss])
## Action items   → use the table from tasks.md
## Open questions
```
Never invent who said what. If the speaker is unclear, write "a participant".

## Talk notes
Thesis in one sentence → main arguments (each with its evidence or example) → notable quotes (short, with [mm:ss]) → resources mentioned (books, tools, links shown) → conclusion.

## Technical notes
Context and goal → architecture or concepts (describe the diagrams shown) → configuration values and commands, **copied exactly, marked "copied from the video, check before running"** → pitfalls and tips mentioned → versions mentioned (software, OS).

## Rules
- Notes are for someone who will not rewatch: complete, but no filler.
- Timestamps on every important fact.
- Same language as the user unless asked; keep technical terms in their original language.
