# Tasks, procedures and checklists

Choose from the video type, or from what the user asked.

## A. Tutorial or demo → step-by-step procedure
The most useful output for IT and technical videos: someone should be able to do the job **without rewatching**.

```
# Procedure: <what it achieves>
Source: <title / link> · Video time: <duration> · Estimated time to do it: <if stated>

## Before you start
- [ ] Prerequisites (OS, versions, hardware, accounts, licences, backups), each with [mm:ss]

## Steps
### 1. <Action verb + object>  [mm:ss]
- Where: <app / screen / menu path, e.g. Services > DemoERP Server>
- Do: <exact action>
- Command / value (copied from the video, check before running):
  `setup.exe /mode=server /port=8124`
- Expected result: <what you should see>
### 2. ...

## Check that it worked
- [ ] <verification shown or said in the video>

## If something goes wrong
- <problems and fixes mentioned in the video>

## Not covered by the video
- <gaps: steps skipped, cut-off commands, things said "as usual">
```

Rules:
- One action per step. Copy commands, paths, ports and settings **exactly** from the frame notes and transcript. Where they differ (spoken "port 8124" vs screen "8142"), show both and flag it.
- A command cut off on screen (`netsh ... localport=8124`) is written as shown, flagged "incomplete on screen". **Never complete it from your own knowledge** unless the user asks; then label the completion "suggested, not from the video".
- Keep the video's order, even if another order looks better. Say so in a note if you think it matters.

## B. Meeting → action items
| # | Action | Owner | Deadline | Priority | Said at |
|---|---|---|---|---|---|
| 1 | Send the budget to finance | Head of IT (role) | Friday | High | [12:40] |

- Owner and deadline only if said; otherwise write "not stated".
- Add **Decisions** and **Waiting on / blockers** lists under the table.
- Offer a CSV version (`tasks.csv`) for Excel, Planner or Trello.

## C. Course or talk → study or action plan
- **Study plan:** sessions of 25–45 minutes mapped to chapters (`Session 1: chapters 1–2 [00:00–14:30], then review the flashcards`).
- **Exercises:** 3–8 practice tasks that use what the video teaches, with the chapter each one practises.
- **"Apply it" checklist** for business or self-improvement talks: concrete actions the speaker recommends, each with [mm:ss].

## Output
Save as `tasks.md` (and `tasks.csv` when there is a table). In the chat, show the steps or the table directly: this is what the user will act on.
