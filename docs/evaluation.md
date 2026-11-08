# Evaluation

## Setup

- Chat model: `qwen3:4b` through Ollama 0.35.1 (the only model used). The embedding model `nomic-embed-text` was not pulled for the demo runs; it was used later only for the retrieval distance check below.
- Machine: Intel Core i9-14900HX (24 cores, 32 threads), 15 GiB RAM, NVIDIA GeForce RTX 4060 Laptop GPU with 8 GiB VRAM. `ollama ps` showed the model fully on the GPU (100% GPU) with a 4096-token context.
- Date: 2026-11-08.
- Runs: the scripted demo (`python -m study_tutor.demo --verbose`) was run three times, each with a fresh temporary data directory. Each run drafts a syllabus, starts a session, answers the first question, simulates a restart, then finishes the topic. A fourth run of the same command, made earlier on the same machine, is shown separately below. The table covers the three main runs only.
- No lesson text, questions or answers are quoted in this note. Raw run logs were kept outside the repository because they contain lesson text.

## Results

Metrics come from the `study_tutor.metrics` log lines of the three runs (15 lines). The `advance` operation is the only tracked operation, split here by command kind. Latency is per operation; LLM calls, retries and failures are totals across the three runs.

| Operation | Command | Runs | Median latency (ms) | Max latency (ms) | LLM calls | Retries | Failures |
|---|---|---|---|---|---|---|---|
| advance | start | 3 | 87130 | 90798 | 6 | 0 | 0 |
| advance | answer | 9 | 6 | 64070 | 3 | 0 | 0 |
| advance | decision | 3 | 3 | 4 | 0 | 0 | 0 |

Reading the table:

- `start` covers the lesson and the quiz: 2 LLM calls per run, 63 to 91 seconds (62.6 s, 87.1 s, 90.8 s).
- Of the nine `answer` operations, only the short-answer grading calls the model: 26.6 s, 63.1 s and 64.1 s. The multiple-choice answers are graded in code and take a few milliseconds, which is why the median is 6 ms.
- `decision` (what to do after a topic) takes a few milliseconds and makes no LLM call.
- Zero retries and zero failures in all 15 operations.
- The earlier fourth run (not in the table) agrees: `start` 76.9 s with 2 LLM calls, short-answer grading 74.9 s with 1 call, no retries or failures. With it added, the `start` median is 82.0 s over four runs.
- The syllabus draft (`draft_syllabus`) is not in the table. The demo does not wrap that call in `track()`, so it produces no metrics line. This is a gap in the demo's instrumentation. A live API check measured the draft at 7.9 s, and the three demo runs produced valid syllabi of three to four topics (the earlier fourth run produced five).

## Retrieval distance check

Run on 2026-11-08 on the same machine, with `nomic-embed-text` through Ollama, to choose the default for `TUTOR_RETRIEVAL_MAX_DISTANCE`. Each query was built the way the lesson step builds it (`"{title}. {summary}"`) and returned the three nearest passages by cosine distance (0 is identical, 2 is opposite). Relevance was labelled by hand, so these are small samples, not a benchmark.

- First set: seven hand-written paragraphs (four about Python, three on other subjects) and the eight passages of `docs/architecture.md`. The nearest relevant passage scored 0.09 to 0.39. The nearest passage for an unrelated topic scored 0.43 to 0.55.
- Second set: twelve passages from two biology notes, a French Revolution note and the README, against 24 topics.

| Topics | Count | Nearest passage | Topics that kept a passage at 0.45 |
|---|---|---|---|
| On-topic | 10 | 0.15 to 0.41 | 10 of 10 |
| Related subject, not in the notes | 8 | 0.24 to 0.451 | 7 of 8 |
| Unrelated | 6 | 0.39 to 0.55 | 3 of 6 |

Reading the check:

- 0.45 kept the relevant passage for every on-topic query in both sets. The one related topic with nothing kept (0.451) asked about something the notes only mention in passing.
- It does not reliably reject unrelated material. Relevant passages reached 0.41 and unrelated ones started at 0.39, so no single cutoff separates them. History topics also kept a third passage from a biology note at 0.43 to 0.45.
- With the `search_query:` and `search_document:` prefixes that the model recommends, every distance dropped (on-topic up to 0.31, unrelated 0.30 to 0.43), so 0.45 would filter nothing. Adding the prefixes needs a new cutoff and a re-index of stored documents.
- Embedding a 300-passage upload took 3.4 s with the model already loaded.

## What worked

- Restart and resume. In all three runs the demo closed every connection, reopened from disk and printed "Resumed at question 2 of 3 with 1 answer already graded." The in-progress session continued from the checkpoint.
- Structured output validity. The quiz and grading calls returned valid structured output on the first attempt: 0 retries and 0 failures across the 15 tracked operations, plus 0 retries in the earlier fourth run. The untracked syllabus call also logged no invalid-output warnings in any run.
- Lesson quality after the reasoning fix. Each lesson was clean Markdown with a worked code example and no planning text. Sizes were roughly 150 to 175 words including headings and code.
- Multiple-choice feedback. In a live API check the correct and incorrect choices were graded correctly. The wrong choice was recorded as a misconception and the topic's next review was scheduled one day later. In the demo runs the wrong first choice produced a 0% score and a plain-language explanation that matched the lesson.
- Short-answer grading caught off-target answers. The demo's scripted short answer does not fit the questions the model invents, and the grader marked it as unrelated with explanatory feedback in every run (3 of 3). In the live API check an off-target answer scored 0.25 with per-criterion comments.
- Upload failure paths. With no embedding model pulled, uploading a document returned 503 `llm_unavailable` naming the model. Uploading a `.docx` returned 422. No orphan document row was left, and no document text appeared in the server log.
- Isolation and privacy. The automated suite has cross-learner isolation tests for the profile, progress, session and document-store repositories, and log lines carry ids, counts, durations and error codes only. None of this depends on the model.

## What failed or was weak

- Reasoning leak (found and fixed). With `reasoning=False`, `qwen3:4b` put its planning text into the lesson content, and the lesson hit the 6000-character cap (about 920 words, cut mid-example). Switching to `reasoning=True` keeps the content clean; this was re-checked live afterwards. The failure was only visible with the real model, which is why it was not caught by the fake-LLM tests.
- Latency. The model reasons internally even when the output is short. A lesson plus quiz takes 1 to 1.5 minutes and short-answer grading up to about 75 seconds. A live check measured lesson plus quiz at about 1m50s and a grading turn at about 1m43s. The UI streams the lesson text, but the quiz and grading steps give no incremental output, so from these latencies they can be expected to look idle for a long time (not separately observed in the UI).
- Grading comment quality. In a live check one per-criterion comment was hallucinated, citing a common beginner example that was not in the learner's answer or the lesson. In the same check a misconception ended up in a criterion comment instead of the dedicated misconception field, so it would not be saved for review. Neither shows up in the numeric score.
- Format drift. The lessons stayed within the prompt's 250-word limit for an intro topic (roughly 150 to 175 words including headings and code), but two of the three ended with a model-added word-count line that is not lesson content.
- Topic scope. The model sometimes drafts an over-broad first topic (the earlier fourth run had one that bundled variables, loops and conditionals into a single title).
- Demo score is always 0%. The demo's scripted answers are fixed, while the model invents different questions each run, so the scripted answers do not fit. The 0% is expected and is not a grading bug. It does mean the demo cannot show a passing score or the mastery path with the real model.
- Not checked live. Document-grounded lessons (the happy path) were not run end to end with a real embedding model; only retrieval distances were measured (see the retrieval distance check). The full path is covered by the automated tests with a fake embedder.
- Sample size. Three runs of one subject on one machine are enough to show the failure modes, but not to put reliable numbers on grading accuracy.

## What I would improve

- Use a larger or more capable model for grading, or add a second validation pass. This addresses the hallucinated criterion comment and the misplaced misconception. A cheap check that every criterion comment is grounded in the learner's answer, plus a schema rule that misconceptions are only valid in their own field, would catch both.
- Cut perceived latency. Stream or show progress for the quiz and grading steps, run lesson and quiz generation concurrently where the quiz does not depend on lesson text, and cap or disable internal reasoning for the grading call.
- Harden the lesson output. Post-process it to strip meta lines such as the word count, keep the character cap as a backstop, and add a live smoke test of lesson content against a real model, since the reasoning leak was invisible to the fake-LLM tests.
- Make the demo informative with a real model. Wrap `draft_syllabus` in `track()` so it appears in the metrics, and have the demo read the generated questions and answer them (right MCQ option, a plausible short answer) so it can reach a passing score and exercise the mastery path.
- Run the upload-then-lesson path live and record whether lessons cite the right passages.
- Tune retrieval on a larger labelled set, with more subjects and documents than the 24 topics above: keep only passages close to the best match as well as under the fixed cutoff, and tell the learner when none of their documents matched a topic.
- Production hardening (not exercised by this evaluation; listed in the README's known limitations): rate limiting on login, and a shared lock (for example in the database) instead of the in-memory per-session lock so more than one API process can run.
