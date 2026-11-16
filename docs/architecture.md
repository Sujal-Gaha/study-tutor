# Architecture

## System

```mermaid
flowchart LR
  Browser["React SPA<br/>(Vite, TanStack Query)"] -- "/api/* JSON + SSE<br/>(same origin via Vite proxy)" --> API["FastAPI app"]
  API --> Auth["JWT cookie auth"]
  API --> Service["TutorService"]
  Service --> Graph["LangGraph tutor graph"]
  Graph --> Checkpoints[("checkpoints.db<br/>AsyncSqliteSaver")]
  Graph --> Model["TutorModel<br/>(Ollama chat / fake)"]
  Graph --> Repos["Repositories"]
  Graph --> Materials["MaterialStore<br/>(ChromaDB per learner)"]
  Repos --> DB[("tutor.db<br/>learners, profiles, topics, progress,<br/>misconceptions, attempts, sessions, documents")]
  Materials --> Embed["Ollama embeddings"]
```

Two kinds of storage, each with one job:
- **Checkpoints** hold the in-flight study session: current topic, lesson, questions, answers so far and the pending interrupt. One LangGraph thread per session, with `thread_id = "<learner_id>:<session_id>"` built on the server.
- **Relational tables** hold durable progress: syllabus, scores, the SM-2 review schedule, misconceptions and attempts. Queries for the dashboard and next-topic choice read only these tables.

Uploaded documents are split into chunks and embedded with the configured Ollama embedding model. The vectors live in ChromaDB (`TUTOR_CHROMA_PATH`); the `documents` table keeps only the filename, size and chunk count.

## Tutor graph

```mermaid
flowchart TD
  START((start)) --> pick_topic
  pick_topic -- "topic chosen" --> retrieve
  pick_topic -- "nothing due / session limit" --> finish
  retrieve --> teach
  teach --> make_quiz
  make_quiz --> ask
  ask -- "interrupt: wait for answer" --> evaluate
  evaluate -- "more questions" --> ask
  evaluate -- "all answered" --> record_progress
  record_progress -- "next topic available" --> decide
  record_progress -- "nothing due / session limit" --> finish
  decide -- "interrupt: continue" --> pick_topic
  decide -- "finish" --> finish
  finish --> END((end))
```

| Node | Responsibility |
|---|---|
| `pick_topic` | Runs `recommend_next` (due reviews, then new topics, then weakest unmastered), skipping topics already studied this session. Sets difficulty and past misconceptions |
| `retrieve` | Searches the learner's Chroma collection for the topic. Returns no sources when no documents are uploaded or no passage is within `TUTOR_RETRIEVAL_MAX_DISTANCE` |
| `teach` | Streams a Markdown lesson (`lesson_delta` events) adapted to difficulty, misconceptions and sources |
| `make_quiz` | Drafts 2 multiple-choice questions and 1 short-answer question (validated, retried) |
| `ask` | `interrupt()` with the public question; resumes with the learner's answer |
| `evaluate` | Multiple choice is graded in code; short answers by the model against the rubric. Emits formative feedback |
| `record_progress` | Idempotently stores scores, misconceptions and the SM-2 schedule, then computes the next topic |
| `decide` | `interrupt()` asking to continue or finish |
| `finish` | Marks the session finished and emits `session_finished` |

Loops terminate. The question loop runs exactly 3 times per topic. The topic loop is bounded by `TUTOR_MAX_TOPICS_PER_SESSION` and by never repeating a topic within a session. `recursion_limit=200` is a backstop.

`ask` and `decide` have no side effects before `interrupt()`, because LangGraph re-runs a node from the top when it resumes. Graph state holds only JSON-serialisable values; Pydantic models are dumped before they enter state and re-validated inside nodes.

## One `advance` call

```mermaid
sequenceDiagram
  participant UI as React StudyPage
  participant API as POST /api/sessions/{id}/advance
  participant S as TutorService
  participant G as LangGraph
  UI->>API: {"kind":"answer","question_index":N,"answer":{...}}
  API->>S: advance(learner, session, command)
  S->>G: aget_state (validate command vs pending interrupt)
  S-->>API: 409/422 JSON if invalid or stale (before streaming)
  S->>G: astream(Command(resume=answer), stream_mode=[custom, updates])
  G-->>UI: data: {"event":"feedback",...}
  G-->>UI: data: {"event":"question",...}  (next interrupt)
```

The command is validated against the pending interrupt before the response starts streaming, so a wrong or repeated command returns a normal JSON error. A per-session `asyncio.Lock` rejects a second concurrent request for the same session; the lock is held in memory, so the API must run as a single process.

## Learner isolation

- The learner id comes only from the verified, httpOnly session cookie.
- Every repository query filters by `learner_id`. A foreign session or document returns 404.
- Graph thread ids are derived on the server from the learner id and an owned session id.
- Each learner has their own Chroma collection (`learner-<id>`).
- Tests: `tests/api/test_isolation.py`, `tests/api/test_documents.py::test_documents_are_private`.

## Persistence and restart

The checkpointer writes after every graph step. Restarting the API and calling `GET /api/sessions/{id}` returns the same lesson, feedback and pending question. `tests/api/test_restart.py` and `pnpm demo:fake` both demonstrate this.
