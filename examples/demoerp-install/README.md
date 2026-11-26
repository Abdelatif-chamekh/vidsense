# Example: a 90-second installation tutorial

Input: `tutorial.mp4` (5 slides plus narration) and its subtitles. Everything here was produced by the VidSense skill.

| File | What it is |
|---|---|
| [`frames/contact_sheet.jpg`](frames/contact_sheet.jpg) | The frames Claude looked at: one per screen change, with timestamps |
| [`timeline.txt`](timeline.txt) | The video record: what was said and shown, merged by time |
| [`summary.md`](summary.md) | Short summary with key points |
| [`tasks.md`](tasks.md) | **Step-by-step procedure (SOP)** with commands copied from the screen, and gaps flagged |
| [`rag_chunks.jsonl`](rag_chunks.jsonl) | Time-stamped passages for a RAG chatbot |
| [`dataset_eval_train.jsonl`](dataset_eval_train.jsonl) / [`dataset_eval_test.jsonl`](dataset_eval_test.jsonl) | Q&A with evidence timestamps, split by chapter (no leakage) |

Note how the SOP marks `netsh advfirewall ... localport=8124` as **incomplete on screen** instead of inventing the rest.
