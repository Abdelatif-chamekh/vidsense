# AI datasets from videos

Three kinds. Ask which one if it's unclear. Most people who say "train my AI" on a few videos actually need **RAG**, not fine-tuning: say so.

| The user wants | Make | File |
|---|---|---|
| A chatbot or assistant that answers from these videos | **RAG chunks** | `rag_chunks.jsonl` |
| To test or measure a chatbot or model | **Evaluation set** | `dataset_eval.jsonl` |
| To change a model's style or skills (needs many examples) | **Fine-tuning set** | `dataset_sft.jsonl` |

## 0. Rights and privacy: check first, every time
1. Look at `meta.json` → `license`. If it is `unknown`, ask: *"Is this your own or your company's video, or one with an open licence (Creative Commons)?"*
   - `own`, `company`, `CC-*`: go ahead.
   - `youtube-standard` (a normal YouTube video by someone else) or still unknown: explain in two sentences that using other people's videos to **train** a model may break YouTube's terms and copyright. Personal testing or private notes are lower risk. Then let the user decide, and put the real licence value in every row.
2. **Privacy:** no personal data in datasets. Remove or replace names of private people, e-mails, phone numbers, faces and voices. Meetings need extra care: use roles ("the project manager"), not names.
3. Every row carries `source` and `license`. The checker refuses rows without them.

## 1. RAG chunks
Run `chunks DIR --seconds 60` (30 for dense tutorials, 90–120 for slow lectures). Chunks never cross a chapter boundary. Each line has: `id, video, source, license, start, end, time, chapter, text`, and the text includes both SAID and SHOWN.
Tell the user: load `rag_chunks.jsonl` into their vector database or RAG tool, and show `video`, `time` and `source` with each answer so users can check it in the video.

## 2. Evaluation set (questions with proof)
One JSON object per line:
```json
{"question": "Which port does the installer use in server mode?",
 "answer": "Port 8124.",
 "evidence": {"start": "00:36", "end": "00:46", "quote": "run setup dot exe in server mode, on port 8124"},
 "type": "fact | procedure | reasoning | visual",
 "difficulty": "easy | medium | hard",
 "source": "<title or URL>", "license": "own"}
```
- 15–50 questions spread over **all** chapters. Include **visual** questions, whose answer is only on screen, so the test also checks reading of slides and code.
- Answers must be fully supported by the evidence span. No outside knowledge.
- Add 2–5 **unanswerable** questions (`"answer": "The video does not say."`), so you can see whether the model admits when it doesn't know.

## 3. Fine-tuning set (chat format)
```json
{"messages": [
  {"role": "system", "content": "You are an assistant for DemoERP administrators."},
  {"role": "user", "content": "How do I install the DemoERP server?"},
  {"role": "assistant", "content": "1. Check the prerequisites ... (steps from the video)"}],
 "evidence": {"start": "00:15", "end": "01:26"}, "source": "...", "license": "own"}
```
- Vary the user questions (beginner and expert wording, French and English if the user's users speak both), but keep the answers faithful to the video.
- Tell the user honestly: fine-tuning usually needs **hundreds to thousands** of good examples, from many videos. With one video, RAG is the better choice.

## 4. Check and split: always
`check-dataset DIR/dataset_eval.jsonl --record DIR` (or `dataset_sft.jsonl`). It reports invalid JSON, missing fields, timestamps after the end of the video, and duplicate questions. **Fix every error**, then run it again.

For training plus testing, add `--split 0.2`: the **last chapters** of the video go to the test file, so test answers come from passages the model never trained on. A random split would leak, and the scores would look better than they are. Rows with errors are left out.

## 5. Hand-over
Tell the user the counts (rows, chapters covered, train/test), where the files are, and the licence recorded. Remind them in one line to review a sample by hand before using it.
