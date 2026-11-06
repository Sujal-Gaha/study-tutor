# Study Tutor — Design Spec

Date: 2026-11-06
Source brief: `LangChain + LangGraph | Project 05 — AI Study Tutor with Memory` (PDF)

## 1. Intent

A tutor that keeps each learner's study progress across sessions and adapts lessons and practice questions to the understanding they have demonstrated. It is a learning project for checkpointing, persistent state, tutoring flows and structured feedback, delivered as a monorepo with a FastAPI + LangGraph backend and a React + TypeScript UI.

### Decisions made with the user

| Topic | Decision |
|---|---|
| Scope | Full Project 05 plus a React UI, built milestone by milestone |
| Identity | Username + password; bcrypt hashes; signed JWT in an httpOnly cookie |
| Monorepo | pnpm workspace (`apps/web`, `packages/*`) + uv project (`apps/api`) + root Makefile |
| UI styling | Tailwind CSS only (hand-built accessible components) |
| Curriculum | LLM drafts a 3–8 topic syllabus from subject + goals at profile creation; it is validated and stored |
| Quiz format | Per topic: 2 multiple-choice (graded in code) + 1 short answer (graded by LLM against a rubric) |
| Stretch goals | Spaced repetition (SM-2), streaming lesson text (SSE), document-grounded material (ChromaDB) |
| Phasing | Part 1 = core + spaced repetition + streaming. Part 2 = document-grounded material. Part 1 leaves a `source_material` seam |
| Architecture | Approach A: one interrupt-driven LangGraph thread per study session (SQLite checkpointer) + relational SQLite tables for durable progress |

## 2. Requirements traceability

Functional (brief → design section):
- Learner profile with subject and goals → §5.2 profiles, §7 `PUT /api/profile`
- Short lessons and practice questions → §6 `teach`, `make_quiz`
- Evaluate answers against a rubric and explain errors → §6 `evaluate`, §5.4 `AnswerFeedback`
- Store completed topics, misconceptions and scores → §5.2 `topic_progress`, `misconceptions`, `attempts`
- Resume a session using a persistent checkpointer → §6 thread per session, §7 `GET /api/sessions/{id}`
- Recommend a next topic based on past results → §5.5 `recommend_next`
- Reset or delete stored progress → §7 `DELETE /api/progress`, `DELETE /api/account`

Non-functional:
- Input validation and clear errors for missing files, model failures, invalid responses → §8
- Model name, endpoints, secrets, retry budgets, timeouts from env vars → §9
- Metrics (latency, tool calls, retries) without credentials or private content → §10
- Modular code, type hints, unit tests, mockable externals → `TutorModel` protocol + `FakeTutorModel`, `MaterialStore` protocol
- External actions read-only or simulated until approved → the only external system is the local Ollama server (read-only inference). Destructive user actions (reset, delete account) require explicit confirmation in the UI; account deletion also re-checks the password.

Acceptance:
- Progress persists after process restart → SQLite files on disk; restart test
- Two learners cannot access each other's records → §11
- Formative feedback, not only a score → `AnswerFeedback.explanation`, `misconception`, `hint`, `correct_answer`
- README documents setup, sample I/O, architecture, tests; clean install runs the demo → delivery tasks

## 3. System overview

```
Browser (React SPA)
  │  same-origin /api/* (Vite proxy in dev)
  ▼
FastAPI app ── auth (JWT cookie) ── routers: auth, profile, progress, sessions, documents, account
  │
  ├── TutorService ── compiled LangGraph (AsyncSqliteSaver → data/checkpoints.db)
  │        │ runtime context: TutorModel, repositories, clock, MaterialStore
  │        ▼
  │     nodes: pick_topic → retrieve → teach → make_quiz → ask ⇄ evaluate → record_progress → decide → finish
  │
  ├── Repositories (aiosqlite → data/tutor.db): learners, profiles/topics, progress, sessions, documents
  ├── TutorModel (Ollama chat via langchain-ollama; FakeTutorModel in tests/demo)
  └── MaterialStore (ChromaDB + Ollama embeddings; fake embeddings in tests)   [Part 2]
```

## 4. Monorepo layout

```
apps/api/src/study_tutor/
  config.py  errors.py  metrics.py  logging_setup.py  clock.py
  db/        database.py schema.sql learners.py profiles.py progress.py sessions.py documents.py
  auth/      passwords.py tokens.py
  llm/       protocol.py prompts.py ollama.py fake.py
  tutor/     schemas.py events.py state.py scheduling.py recommend.py grading.py nodes.py graph.py service.py
  documents/ parsing.py chunking.py store.py            [Part 2]
  api/       app.py deps.py errors.py cookies.py routes/{health,auth,profile,progress,sessions,account,documents}.py
  main.py    openapi.py  demo.py
apps/web/src/
  api/ (http.ts client.ts sse.ts types.ts)  app/ (router.tsx Layout.tsx RequireAuth.tsx)
  components/ui/  features/{auth,onboarding,dashboard,study,settings,documents}/  test/
packages/api-types/   openapi.json + generated schema.d.ts
```

## 5. Domain

### 5.1 Identifiers and time
- IDs are UUID4 strings generated server-side. Timestamps are ISO-8601 UTC strings (`2026-11-06T17:04:00+00:00`), produced by an injectable `Clock`.

### 5.2 SQLite schema (`data/tutor.db`)
- `learners(id, username UNIQUE NOCASE, password_hash, created_at)`
- `profiles(learner_id PK→learners CASCADE, subject, goals, created_at)`
- `topics(id, learner_id→learners CASCADE, position, title, summary, UNIQUE(learner_id, position))`
- `topic_progress(learner_id, topic_id→topics CASCADE, attempts, last_score, best_score, mastered, easiness, repetitions, interval_days, due_at, last_studied_at, PK(learner_id, topic_id))`
- `misconceptions(id, learner_id, topic_id→topics CASCADE, description, created_at)`
- `attempts(id, learner_id, session_id, topic_id→topics CASCADE, question_index, question_kind, score, created_at, UNIQUE(session_id, topic_id, question_index))` — answer text is never stored.
- `sessions(id, learner_id→learners CASCADE, status 'active'|'finished', created_at, updated_at)`
- `documents(id, learner_id→learners CASCADE, filename, size_bytes, chunk_count, created_at)` [Part 2]

All access goes through repository methods that take `learner_id` as their first argument and include it in every `WHERE` clause.

### 5.3 Quiz schemas
- `MCQuestion{kind:"mcq", prompt, options[4] unique, correct_index 0–3, option_rationales[4], explanation}`
- `ShortAnswerQuestion{kind:"short", prompt, rubric: RubricCriterion[1–4], reference_answer}`
- `QuizDraft{mcq: MCQuestion[2], short_answer: ShortAnswerQuestion}` — the LLM output schema; flattened to `[mcq0, mcq1, short]`.
- Public views (`QuestionPublic`) never include `correct_index`, `option_rationales`, `rubric` details beyond descriptions, or `reference_answer`.

### 5.4 Grading
- MCQ: deterministic. Score 1.0 or 0.0. Wrong answer feedback = rationale of the chosen option + the question explanation; misconception = `Chose "<option>": <rationale>`.
- Short answer: LLM returns `RubricGrade{criteria: CriterionResult[]{criterion, met, comment}, misconception?, explanation, hint?}`. Score is computed in code as `met / total` (never trusted from the model). Criteria must match the rubric 1:1 (validated).
- `AnswerFeedback{question_index, kind, score 0–1, correct (score ≥ 0.7), explanation, misconception?, hint?, criteria[], correct_answer}`.

### 5.5 Progress, spaced repetition, recommendation
- Topic score = mean of the topic's question scores in that session. `mastered` = best score ≥ 0.8.
- Misconceptions: each graded answer may report one. A topic result scoring ≥ 0.8 first clears that topic's earlier misconceptions (they count as resolved); the result's own misconceptions are then stored, de-duplicated. The 5 most recent are shown and passed to prompts.
- SM-2: quality `q = round(score × 5)`. q < 3 → repetitions 0, interval 1 day. Otherwise repetitions+1, interval 1 → 6 → round(prev × EF). EF' = max(1.3, EF + 0.1 − (5−q)(0.08 + (5−q)·0.02)). `due_at = studied_at + interval`.
- `recommend_next(statuses, now, exclude)` order: (1) reviews due (`due_at ≤ now`, earliest first), (2) next unstarted topic by syllabus position, (3) weakest unmastered topic (lowest last score), (4) `None` = all caught up. `exclude` = topics already studied in the current session.
- Difficulty for a topic: never attempted or last score < 0.5 → `intro`; < 0.8 → `core`; ≥ 0.8 → `stretch`. Open misconceptions for the topic are passed to the lesson and quiz prompts.

## 6. Tutor graph

One LangGraph thread per study session: `thread_id = "{learner_id}:{session_id}"`, built server-side only.

State (`TutorState`, JSON-serialisable dicts only — LangGraph warns that deserialising unregistered Pydantic types will be blocked):
`learner_id, session_id, topics_done[], topic?, sources[], lesson, questions[], question_index, feedback[], next_recommendation?, finish_requested, finished_reason?`

Flow:
```
START → pick_topic ─(topic)→ retrieve → teach → make_quiz → ask ⇄ evaluate
            └─(none)→ finish                                     │
                                         (all answered) → record_progress
                                   record_progress ─(next exists & under limit)→ decide ─(continue)→ pick_topic
                                                   └─(otherwise)→ finish          └─(finish)→ finish → END
```
- `ask` and `decide` call `interrupt()` and contain no side effects before it (LangGraph re-runs the node on resume).
- `teach` streams lesson deltas with `get_stream_writer()`; the API turns them into SSE.
- `record_progress` is idempotent: if `attempts` already has rows for `(session_id, topic_id)`, it does nothing.
- Termination: the question loop is bounded by 3 questions; the topic loop by `max_topics_per_session` and the `exclude` set; `recursion_limit` is set as a backstop.
- `retrieve` is a no-op in Part 1 (`sources=[]`) and queries `MaterialStore` in Part 2.

Dependencies reach nodes through LangGraph runtime context (`Runtime[TutorContext]`), so tests inject `FakeTutorModel`, temp databases and a fixed clock.

## 7. HTTP API

All routes under `/api`. Errors use `{"detail": str, "code": str}`.

| Method | Path | Notes |
|---|---|---|
| GET | `/health` | `{status, model}` |
| POST | `/auth/register` | `{username, password}` → 201 `LearnerOut`, sets cookie |
| POST | `/auth/login` | → 200 `LearnerOut`, sets cookie; 401 on bad credentials (same message for unknown user) |
| POST | `/auth/logout` | 204, clears cookie |
| GET | `/auth/me` | `LearnerOut{id, username, has_profile}` |
| PUT | `/profile` | `{subject, goals}` → drafts and stores syllabus; 409 if a profile exists |
| GET | `/profile` | `ProfileOut{subject, goals, topics[]}`; 404 if none |
| GET | `/progress` | per-topic progress, misconceptions, due dates, recommendation |
| DELETE | `/progress?scope=progress\|all` | `progress` clears scores/sessions/checkpoints; `all` also removes profile + syllabus |
| DELETE | `/account` | `{password}` → deletes learner and all data, clears cookie |
| POST | `/sessions` | start new or return the active session `{session_id, resumed}` |
| GET | `/sessions/{id}` | `SessionView` snapshot for reload/resume |
| POST | `/sessions/{id}/advance` | `AdvanceCommand` (`start` / `answer` / `decision`) → SSE stream of `TutorEvent` |
| POST/GET/DELETE | `/documents[/{id}]` | Part 2 upload/list/delete |

`TutorEvent` (discriminated by `event`): `topic_started`, `lesson_delta`, `question`, `feedback`, `topic_complete`, `decision`, `session_finished`, `error`. Errors raised mid-stream are sent as an `error` event, then the stream ends.

A per-session `asyncio.Lock` rejects concurrent `advance` calls with 409. The app runs as a single process (documented).

## 8. Errors and validation
- `AppError` hierarchy → HTTP: `AuthError` 401, `NotFoundError` 404 (also used for other learners' resources), `ConflictError` 409, `InvalidInputError` 422, `LLMOutputError` 502 (invalid model output after retries), `LLMUnavailableError` 503 (connection failure or timeout).
- Model output is parsed into Pydantic schemas; validation failures are retried up to `TUTOR_LLM_MAX_RETRIES` times.
- Inputs: username 3–32 `[A-Za-z0-9_.-]`; password 8–72 bytes; subject 2–100 chars; goals 5–500 chars; short answers 1–2000 chars; MCQ selection 0–3; uploads ≤ `TUTOR_MAX_UPLOAD_MB`, types `.pdf .md .txt`, non-empty extractable text.
- Learner text is wrapped in delimited blocks in prompts, and system prompts instruct the model to treat it as data.

## 9. Configuration (`TUTOR_` env prefix, `apps/api/.env`)
`OLLAMA_BASE_URL, OLLAMA_MODEL, LLM_TIMEOUT_SECONDS, LLM_MAX_RETRIES, DATABASE_PATH, CHECKPOINT_PATH, JWT_SECRET (required, ≥ 32 chars), JWT_TTL_MINUTES, COOKIE_SECURE, CORS_ORIGINS, MAX_TOPICS_PER_SESSION, EMBEDDING_MODEL, CHROMA_PATH, MAX_UPLOAD_MB`. `make setup` generates `JWT_SECRET`.

## 10. Metrics
`track(operation, **ids)` records latency, LLM call count, retries and failures in a `ContextVar`, and logs one JSON line on logger `study_tutor.metrics`. Only ids, counts, durations, operation names and error codes are logged — never passwords, tokens, subjects, goals, answers, lesson text or document content. Every HTTP request is also logged with method, route template, status and latency.

## 11. Learner isolation
- The learner id comes only from the verified JWT cookie.
- Every repository query filters by `learner_id`; a session or document owned by someone else returns 404.
- Thread ids are derived server-side from the learner id + an owned session id.
- Chroma collections are per learner (`learner-<id>`) [Part 2].
- Tests: two learners, cross-access attempts on every learner-scoped endpoint.

## 12. Frontend
- React 19 + TypeScript + Vite + Tailwind; React Router (data router); TanStack Query for server state; types from `@study-tutor/api-types`.
- Pages: Login, Register, Onboarding (subject + goals → syllabus), Dashboard (progress + recommendation + start/resume), Study (streamed lesson, question cards, feedback, decision), Settings (reset / start over / delete account), Documents [Part 2].
- SSE is consumed with `fetch` + a stream parser (POST bodies are not possible with `EventSource`).
- Lessons render as Markdown via `react-markdown` (raw HTML disabled).
- Tests: Vitest + Testing Library + MSW 3. React Router 8.

## 13. Testing strategy
- Unit: schemas, grading, SM-2, recommendation, routing functions, prompts, password/token helpers, SSE parser.
- Integration (backend): API with `FakeTutorModel`, temp SQLite files, fixture course `tests/fixtures/tiny_course.json`.
- Failure paths: invalid model output after retries → 502/`error` event; Ollama unreachable → 503; missing profile → 409; bad upload → 422.
- Graph termination test for the topic loop and the question loop.
- Restart test: close app, reopen with the same files, progress and pending question are intact.
- Isolation test: two learners.
- Frontend: component and page tests with MSW.

## 14. Deliverables
README (setup, sample input/output, architecture, tests), `docs/architecture.md` (Mermaid system + graph diagrams), `apps/api/sample_data/`, `make demo` / `make demo-fake`, `.env.example`, `docs/evaluation.md`.
