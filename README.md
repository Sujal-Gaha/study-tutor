# Study Tutor

An AI study tutor that remembers each learner's progress across sessions. A learner picks a subject and goals, the tutor drafts a syllabus, then teaches one topic at a time with a streamed lesson and a short quiz. Scores, misconceptions and a spaced-repetition schedule decide what comes next, and the lessons adapt to what the learner has shown they understand. LangGraph drives the tutoring flow on a local Ollama model; a React UI talks to it through a FastAPI backend.

## Features

- Learner accounts with cookie-based sessions.
- A drafted syllabus for the learner's subject and goals.
- Streamed Markdown lessons, adapted to difficulty and past misconceptions.
- A quiz per topic: 2 multiple-choice questions and 1 short-answer question, with rubric-based feedback (explanation, misconception, hint and model answer).
- SM-2 spaced repetition and next-topic recommendation (due reviews, new topics, then weakest unmastered).
- Sessions resume after a page reload or an API restart.
- Reset progress, start over, or delete the account from Settings.
- Document-grounded lessons: upload `.pdf`, `.md` or `.txt` study material and lessons cite the closest passages from it as sources.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (installs Python 3.13 for you)
- Node.js 24+ and pnpm 11+
- [Ollama](https://ollama.com/), with the server running (`ollama serve` if it isn't a system service) and two models pulled:

```sh
ollama pull qwen3:4b          # chat model (TUTOR_OLLAMA_MODEL)
ollama pull nomic-embed-text  # embedding model for document grounding (TUTOR_EMBEDDING_MODEL)
```

The embedding model is only needed when you upload documents. Lessons without documents need the chat model alone.

## Quick start

```sh
pnpm run setup # uv sync, pnpm install, creates apps/api/.env and generates TUTOR_JWT_SECRET
pnpm dev       # API on http://127.0.0.1:8000, UI on http://localhost:5173
```

Open http://localhost:5173. The Vite dev server proxies `/api/*` to the backend, so the browser only talks to one origin. If port 8000 is taken, run `API_PORT=8010 pnpm dev`; the proxy follows it.

### Commands

| Command | What it does |
|---|---|
| `pnpm run setup` | `uv sync`, `pnpm install`, creates `apps/api/.env` from `.env.example` and appends a random `TUTOR_JWT_SECRET` |
| `pnpm dev` | Runs `dev:api` and `dev:web` together in parallel |
| `pnpm dev:api` | FastAPI with reload on `127.0.0.1:$(API_PORT)` (default 8000) |
| `pnpm dev:web` | Vite dev server on port 5173 |
| `pnpm test` | pytest and vitest |
| `pnpm lint` | ruff and oxlint |
| `pnpm typecheck` | `mypy --strict` and `tsc` |
| `pnpm api-types` | Regenerates `packages/api-types` from the API's OpenAPI schema |
| `pnpm db:seed` | Seeds initial admin and user accounts into SQLite |
| `pnpm db:reset` | Resets the SQLite databases and vector storage (pass `--seed` to re-seed) |
| `pnpm demo` | Scripted session against the real Ollama model |
| `pnpm demo:fake` | The same scripted session with a fake model; no Ollama needed |

`API_PORT` overrides the API port for `dev`, `dev:api` and the web proxy: `API_PORT=8010 pnpm dev`.

## Demo

`pnpm demo:fake` runs one study session in two halves with a simulated process restart in between. It closes every connection, reopens the SQLite and checkpoint files from disk, and resumes at the pending question. `pnpm demo` does the same against Ollama, so lesson and question text will differ per run.

### Sample input/output

`pnpm demo:fake` (session id, review date and temp directory vary per run):

````text
Drafting a syllabus for Python programming…
Syllabus: Variables, Conditionals, Loops, Functions

=== Part 1: starting session af4509d5 ===

Topic: Variables (new, intro)

## Variables

A **variable** is a name that refers to a value.

```python
rows = 120
print(rows * 2)
```

Here `rows` stores 120, and the program reuses it on the next line. Names may contain letters, digits and underscores, but cannot start with a digit. 

Question 1 of 3: What does `rows = 120` do?
  0. Stores 120 under the name rows
  1. Checks whether rows equals 120
  2. Prints 120
  3. Deletes rows
> Answer: option 0
Correct (100%): A single = assigns a value to a name.


Question 2 of 3: Which of these is a valid variable name?
  0. 2rows
  1. total_rows
  2. total-rows
  3. class

=== Simulated restart: every connection closed, reopening from disk ===
Resumed at question 2 of 3 with 1 answer already graded.
> Answer: option 0
Not quite (0%): Names cannot start with a digit. Names use letters, digits and underscores and cannot start with a digit.
  Watch out: Chose "2rows": Names cannot start with a digit.


Question 3 of 3: Explain what a variable is in your own words.
> Answer: A variable is a name that refers to a value, so the program can reuse the correct value later.
Correct (100%): Your answer covers the key idea.

Topic complete: Variables, score 67%
Up next would be: Conditionals
Session finished: learner_finished

=== Progress ===
- Variables: 1 attempt, last score 67%, next review 2026-11-09T10:47:01.290217+00:00
- Conditionals: not started
- Loops: not started
- Functions: not started

Demo data kept in /tmp/study-tutor-demo-_vsna6m8
````

## Configuration

Settings are read from `TUTOR_*` environment variables and `apps/api/.env`, only in `apps/api/src/study_tutor/config.py`. Paths are relative to `apps/api`. See `apps/api/.env.example`.

| Variable | Default | Purpose |
|---|---|---|
| `TUTOR_OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL |
| `TUTOR_OLLAMA_MODEL` | `qwen3:4b` | Chat model for syllabus, lessons, quizzes and grading |
| `TUTOR_OLLAMA_REASONING` | `true` | Separate thinking tokens (`true` for thinking models like `qwen3:4b`; `false` to omit `think` for non-thinking models like `mistral:7b`) |
| `TUTOR_LLM_TIMEOUT_SECONDS` | `60` | Timeout for one model call |
| `TUTOR_LLM_MAX_RETRIES` | `2` | Retries for invalid or failed model output (0 to 5) |
| `TUTOR_DATABASE_PATH` | `data/tutor.db` | SQLite file for learners, progress and documents |
| `TUTOR_CHECKPOINT_PATH` | `data/checkpoints.db` | SQLite file for LangGraph session checkpoints |
| `TUTOR_JWT_SECRET` | none (required) | Signing key for session cookies, at least 32 characters. `pnpm run setup` generates one; never commit it. Example: `TUTOR_JWT_SECRET=<random string of 32+ characters>` |
| `TUTOR_JWT_TTL_MINUTES` | `10080` | Session cookie lifetime (7 days) |
| `TUTOR_COOKIE_SECURE` | `false` | Set to `true` when serving over HTTPS |
| `TUTOR_CORS_ORIGINS` | `["http://localhost:5173"]` | JSON list of allowed browser origins |
| `TUTOR_MAX_TOPICS_PER_SESSION` | `3` | Topics studied in one session (1 to 10) |
| `TUTOR_EMBEDDING_MODEL` | `nomic-embed-text` | Ollama embedding model for uploaded documents |
| `TUTOR_EMBEDDING_TIMEOUT_SECONDS` | `120` | Timeout for one embedding call (an upload, or the lookup before a lesson) |
| `TUTOR_RETRIEVAL_MAX_DISTANCE` | `0.45` | Cosine distance (above 0, up to 2) above which an uploaded passage counts as unrelated to the topic and is not used |
| `TUTOR_CHROMA_PATH` | `data/chroma` | ChromaDB directory for per-learner document vectors |
| `TUTOR_MAX_UPLOAD_MB` | `5` | Largest accepted upload (1 to 50) |

## Architecture

The API owns a LangGraph graph that pauses with `interrupt()` for each answer and decision, checkpointing to SQLite so a session survives a restart. Durable progress lives in separate relational tables, and uploaded documents live in a per-learner ChromaDB collection. See [docs/architecture.md](docs/architecture.md) for the diagrams, node table and isolation model; the original design is in `docs/superpowers/specs/`.

## API

All routes need the session cookie except `/api/health`, register, login and logout. Errors are `{"detail": str, "code": str}`. Interactive docs are served by the API at `http://127.0.0.1:8000/docs` (use your `API_PORT` if you changed it).

| Path | Method | Purpose |
|---|---|---|
| `/api/health` | GET | Liveness and configured chat model |
| `/api/auth/register` | POST | Create an account and sign in |
| `/api/auth/login` | POST | Sign in |
| `/api/auth/logout` | POST | Clear the session cookie |
| `/api/auth/me` | GET | Current learner |
| `/api/profile` | PUT, GET | Create the study profile (drafts the syllabus), or read it |
| `/api/progress` | GET, DELETE | Syllabus progress and recommendation, or reset it (`?scope=progress` or `all`) |
| `/api/sessions` | POST | Start a study session or resume the open one |
| `/api/sessions/{session_id}` | GET | Current session state: lesson, feedback and pending question |
| `/api/sessions/{session_id}/advance` | POST | Send `start`, `answer` (with the `question_index` being answered) or `decision`; streams the tutor's events over SSE |
| `/api/account` | DELETE | Delete the account and all its data |
| `/api/documents` | POST, GET | Upload a study document (multipart `file`, refused with 413 above `TUTOR_MAX_UPLOAD_MB`), or list uploads |
| `/api/documents/{document_id}` | DELETE | Delete a document and its vectors |

## Testing

```sh
pnpm test         # pytest + vitest
pnpm lint         # ruff + oxlint
pnpm typecheck    # mypy --strict + tsc
pnpm api-types    # regenerate packages/api-types after changing API schemas
```

Backend tests use a fake chat model and fake embeddings, so they need neither Ollama nor network access. `apps/api/tests/test_docs.py` fails if the architecture doc misses a graph node, or this README misses a setting or endpoint.

## Project layout

```
apps/
  api/            Python 3.13 · uv · FastAPI · LangGraph · SQLite · ChromaDB
    sample_data/  Profile and course used by the demo
    scripts/      Setup and seeding scripts
    src/study_tutor/
      api/        Routes, models, dependencies, error handlers
      auth/       Password hashing, JWT cookies
      db/         SQLite schema and repositories
      documents/  Parsing, chunking, ChromaDB material store
      llm/        TutorModel protocol, Ollama and fake implementations
      tutor/      Graph, nodes, grading, SM-2 scheduling, TutorService
  web/            React 19 · TypeScript · Vite · Tailwind CSS · TanStack Query
    src/features/ auth, onboarding, dashboard, study, documents, settings
packages/
  api-types/      TypeScript types generated from the API's OpenAPI schema
docs/             Architecture overview, design specs and implementation plans
```

## Metrics and privacy

- `study_tutor.http` logs one JSON line per request: method, matched route, status and latency.
- `study_tutor.metrics` logs one JSON line per tracked operation: operation name, learner, session and document ids, outcome or error code, latency, and LLM call, retry and failure counts.
  The `advance` metric also logs the command kind (`start`, `answer`, and so on).
- Unhandled-error log lines carry the exception type name plus the request method and path (or the session id for tutor-graph failures), never the message or any content.
- Passwords, tokens, cookies, subjects, goals, answers, lesson text, quiz content and document text are never logged. Uvicorn tracebacks are reduced to the exception type name, and aiosqlite statement logging is suppressed (that logger is capped at INFO) for the same reason.

## Troubleshooting

- **"The tutor model is unavailable"**: start Ollama and run `ollama pull qwen3:4b` (or the model in `TUTOR_OLLAMA_MODEL`). A similar message for the embedding model means `ollama pull nomic-embed-text`.
- **Port 8000 is busy**: `API_PORT=8010 pnpm dev`.
- **"This session is already working on a request"**: another request for the session is still running. Wait for it to finish or reload the page.
- **"A study request is still running"** when resetting or deleting your account: a lesson or grading run is still in progress. Wait for it to finish, then try again.
- **Reset all local data**: run `pnpm db:reset`.

## Limitations

- Single API process: the per-session locks are held in memory.
- Short answers are graded by a small local model and can be wrong.
- Set `TUTOR_COOKIE_SECURE=true` when serving over HTTPS.
- There is no rate limiting on login.
- Logging out does not revoke the stateless 7-day session token; it only clears the cookie.
- Same-site pages, such as other apps on `localhost` ports, can send cookie-bearing requests to the API.
- A deleted document's chunks can remain in an active session's checkpoint until that session ends or is reset.
- The `TUTOR_RETRIEVAL_MAX_DISTANCE` default (0.45) is tuned for `nomic-embed-text` and filters only clearly unrelated passages. In a small check, relevant passages scored up to 0.41 and some unrelated ones as low as 0.39, so an unrelated passage can still reach a lesson (see [docs/evaluation.md](docs/evaluation.md)). A different `TUTOR_EMBEDDING_MODEL` needs its own value.
- Do not enable `LANGSMITH_TRACING`: it would export lesson, answer and feedback content.

## Evaluation

See [docs/evaluation.md](docs/evaluation.md).
