# Study Tutor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the AI Study Tutor with Memory (Project 05): a LangGraph tutoring engine with persistent per-learner progress, a FastAPI backend, and a React + TypeScript UI, in the existing pnpm + uv monorepo.

**Architecture:** Each study session is one LangGraph thread checkpointed to SQLite (`AsyncSqliteSaver`). The graph pauses with `interrupt()` for answers and topic decisions. Durable progress (syllabus, scores, misconceptions, SM-2 review schedule) lives in ordinary SQLite tables behind learner-scoped repositories. FastAPI exposes JSON endpoints plus one SSE endpoint that drives the graph and streams lesson text. The React SPA reads it through a typed client generated from OpenAPI.

**Tech Stack:** Python 3.13, uv, FastAPI 0.162 (native `fastapi.sse`), LangGraph 1.2, langgraph-checkpoint-sqlite 3.1, langchain-ollama 1.1, Pydantic 2.14, aiosqlite, bcrypt, PyJWT, pytest; React 19, TypeScript 7, Vite 8, Tailwind CSS 4, React Router 8, TanStack Query 5, react-markdown, Vitest 5, Testing Library, MSW 3; ChromaDB + langchain-chroma (Part 2).

**Spec:** `docs/superpowers/specs/2026-11-06-study-tutor-design.md`

## Plan files (execute in order)

| File | Tasks | Delivers |
|---|---|---|
| `00-index.md` | — | Constraints, review focus, file map, conventions |
| `01-foundation.md` | 1–6 | Config, errors, metrics, DB + repositories, SM-2, auth helpers, quiz schemas + grading |
| `02-tutor-engine.md` | 7–12 | LLM protocol, prompts, fake + Ollama models, recommendation, graph, `TutorService` |
| `03-api.md` | 13–17 | FastAPI app, auth, profile/progress, sessions + SSE, account deletion, OpenAPI types |
| `04-web.md` | 18–25 | React app: client, auth, onboarding, dashboard, study flow, settings |
| `05-documents.md` | 26–29 | Part 2: document upload, ChromaDB retrieval, grounded lessons, Documents UI |
| `06-delivery.md` | 30–32 | Demo CLI + sample data, architecture docs, README, evaluation note |

Each task ends with green tests and a commit. Tasks within a file depend on earlier tasks; read the **Interfaces** block of each task for the names it consumes.

## Global Constraints

- Python `>=3.13,<3.14`, managed by uv in `apps/api`. Every Python command runs from `apps/api` as `uv run …`.
- Node `>=24`, pnpm 11 workspace. Frontend commands run from the repo root as `pnpm --filter @study-tutor/web …`, or with `make`.
- `mypy --strict` must pass for `apps/api/src`. `ruff check` and `ruff format --check` must pass. `tsc -b` and `oxlint` must pass.
- All env vars use the `TUTOR_` prefix and are read only in `study_tutor/config.py`. `TUTOR_JWT_SECRET` is required and must be at least 32 characters.
- Error responses are always `{"detail": str, "code": str}` (validation errors may add `errors: [{loc, msg}]`, with no `input` values).
- Graph state holds only JSON-serialisable values (dicts, lists, str, int, float, bool, None). Pydantic models are dumped with `model_dump(mode="json")` before entering state and re-validated in nodes. (LangGraph 1.2 warns that deserialising unregistered Pydantic types from checkpoints will be blocked.)
- `ask` and `decide` nodes must have no side effects before `interrupt()` (LangGraph re-runs the node from the top on resume).
- Every repository method that reads or writes learner data takes `learner_id` as its first argument and filters by it.
- Never log passwords, tokens, cookies, subjects, goals, answers, lesson text, quiz content or document text. Metrics log ids, counts, durations, operation names and error codes only.
- Timestamps are ISO-8601 UTC strings from the injected `Clock`. IDs are `uuid4().hex`.
- Short answers 1–2000 chars; username 3–32 `[A-Za-z0-9_.-]`; password 8–72 bytes; subject 2–100 chars; goals 5–500 chars.
- Quiz per topic: exactly 2 MCQ (4 options) + 1 short answer. `PASS_THRESHOLD = 0.7`. `MASTERY_THRESHOLD = 0.8`.
- API response models that have defaulted fields inherit `OutputModel` (sets `json_schema_serialization_defaults_required=True`) so generated TypeScript marks them required.
- The UI uses Tailwind utility classes only (no component library). Interactive elements are keyboard reachable with visible focus, and form errors are announced (`role="alert"`).
- Single API process. The per-session `asyncio.Lock` assumes one worker; this is documented in the README.
- Git: Task 1 commits the existing skeleton on `main`, then creates branch `feat/study-tutor`. Commit after every task with Conventional Commit messages.

## Review Focus

These inputs and failure modes are implied by the spec but easy to miss. Each one has a test pinned in the owning task:

1. **Model returns malformed or incomplete JSON** (wrong option count, rubric/criteria count mismatch, duplicate options). Expected: retried up to `TUTOR_LLM_MAX_RETRIES`, then a clear 502 or an SSE `error` event, and the session stays resumable. Tests: Task 8 `test_structured_retries_then_raises_output_error`, Task 8 `test_grade_rejects_criteria_count_mismatch`, Task 11 `test_quiz_failure_leaves_session_resumable`.
2. **Ollama not running or model not pulled.** Expected: 503 with "Check that Ollama is running", no stack trace leaked, and the UI shows the message with a retry. Tests: Task 8 `test_connection_error_maps_to_unavailable`, Task 15 `test_profile_returns_503_when_model_unavailable`, Task 23 `shows a model error with a retry button`.
3. **Browser reload or server restart mid-question.** Expected: the same lesson, question and earlier feedback come back from the checkpoint; answering continues the session. Tests: Task 12 `test_service_survives_restart`, Task 16 `test_restart_preserves_pending_question`, Task 23 `restores a session from the snapshot`.
4. **Learner B guesses learner A's session id**, or replays a cookie after A deleted their account. Expected: 404 or 401, never data. Tests: Task 16 `test_learners_cannot_access_each_other`, Task 16 `test_deleted_account_cookie_is_rejected`.
5. **Double-submit or a second tab**: two `advance` calls race, or an answer is posted while the graph waits for a decision. Expected: 409 with a clear message, and no double-counted progress. Tests: Task 12 `test_concurrent_advance_is_rejected`, Task 12 `test_answer_when_decision_pending_is_conflict`, Task 4 `test_record_topic_result_is_idempotent`.

## File map

```
apps/api/
  pyproject.toml                      deps (modified in Tasks 1, 5, 26)
  .env.example                        all TUTOR_ vars
  sample_data/demo_course.json        fake course for `make demo-fake` (Task 30)
  sample_data/demo_profile.json       demo subject/goals/answers (Task 30)
  src/study_tutor/
    config.py                         Settings (Task 1)
    errors.py                         AppError hierarchy (Task 1)
    clock.py                          Clock type, utc_now, to_iso, from_iso (Task 1)
    metrics.py                        RunMetrics, track, record_llm_call (Task 1)
    logging_setup.py                  configure_logging (Task 1)
    db/database.py                    Database (Task 2)
    db/schema.py                      SCHEMA DDL string (Task 2, extended Task 26)
    db/learners.py                    Learner, LearnerRepo (Task 2)
    db/profiles.py                    Topic, Profile, ProfileRepo (Task 3)
    db/sessions.py                    StudySession, SessionRepo (Task 3)
    db/progress.py                    TopicProgress, TopicResult, ProgressRepo (Task 4)
    db/documents.py                   DocumentRecord, DocumentRepo (Task 26)
    auth/passwords.py                 hash_password, verify_password, dummy_hash (Task 5)
    auth/tokens.py                    create_access_token, decode_access_token (Task 5)
    tutor/scheduling.py               ReviewState, next_review (Task 4)
    tutor/schemas.py                  quiz, answer, grading, topic, command schemas (Task 6)
    tutor/grading.py                  grade_mcq, feedback_from_rubric, topic_score, difficulty_for (Task 6)
    llm/protocol.py                   TutorModel protocol (Task 7)
    llm/prompts.py                    message builders (Task 7)
    llm/fake.py                       FakeCourse, FakeTutorModel (Task 7)
    llm/ollama.py                     OllamaTutorModel (Task 8)
    tutor/recommend.py                TopicStatus, Recommendation, recommend_next (Task 9)
    tutor/events.py                   TutorEvent union + public views (Task 10)
    tutor/state.py                    TutorState (Task 10)
    tutor/routing.py                  route_* functions (Task 10)
    tutor/nodes.py                    TutorContext + node functions (Task 11)
    tutor/graph.py                    build_tutor_graph, RECURSION_LIMIT (Task 11)
    tutor/service.py                  TutorService, SessionView (Task 12)
    documents/parsing.py              extract_text (Task 26)
    documents/chunking.py             split_text (Task 26)
    documents/store.py                MaterialStore protocol, ChromaMaterialStore (Task 27)
    api/app.py                        create_app, ROUTERS (Task 13)
    api/app_state.py                  Services dataclass (Task 13, extended Task 28)
    api/deps.py                       get_services, current_learner (Task 13)
    api/errors.py                     error handlers, ErrorOut (Task 13)
    api/cookies.py                    session cookie helpers (Task 14)
    api/models.py                     API request/response models (Tasks 14–16)
    api/routes/health.py              (Task 13)
    api/routes/auth.py                (Task 14)
    api/routes/profile.py             (Task 15)
    api/routes/progress.py            (Task 15)
    api/routes/sessions.py            (Task 16)
    api/routes/account.py             (Task 16)
    api/routes/documents.py           (Task 28)
    main.py                           create_app re-export + run() (Task 13)
    openapi.py                        build_schema (Task 17)
    demo.py                           scripted CLI demo (Task 30)
  tests/
    conftest.py                       settings/db/fake-model fixtures (grows per task)
    fixtures/tiny_course.json         tiny fixture course (Task 7)
    sse.py                            parse_sse helper for API tests (Task 16)
    test_*.py, tutor/, llm/, api/, documents/   (per task)
apps/web/src/
  api/http.ts  api/types.ts  api/client.ts  api/sse.ts            (Task 18)
  app/router.tsx app/Layout.tsx app/RequireAuth.tsx app/queryClient.ts (Task 19)
  components/ui/*.tsx                                             (Task 19)
  features/auth/*                                                  (Task 20)
  features/onboarding/*                                            (Task 21)
  features/dashboard/*                                             (Task 22)
  features/study/*                                                 (Tasks 23–24)
  features/settings/*                                              (Task 25)
  features/documents/*                                             (Task 29)
  test/server.ts test/render.tsx test/fixtures.ts                  (Task 18)
packages/api-types/openapi.json, src/schema.d.ts                   (regenerated in Tasks 17, 28)
docs/architecture.md docs/evaluation.md README.md                  (Tasks 31–32)
```

## Conventions used by every task

- **Running backend tests:** `cd apps/api && uv run pytest <path> -v`. Shared fixtures live in `apps/api/tests/conftest.py`; each task lists the fixtures it adds. Test packages use plain directories (pytest `rootdir`-relative imports via `pythonpath = ["tests"]`, set in Task 1).
- **Running frontend tests:** `pnpm --filter @study-tutor/web test -- <path>`.
- **"Add to <file>" blocks:** when a block for an existing file starts with imports, merge those imports into the file's top-level import section; don't paste them mid-file (ruff E402 cannot be auto-fixed).
- **Formatting:** code blocks in this plan show content, not final formatting. Before the gate, run `cd apps/api && uv run ruff format . && uv run ruff check --fix .`, which sorts imports (`conftest` and `sse` count as third-party) and wraps lines.
- **Full gate before each commit:** `make lint typecheck test` from the repo root.
- **Commits:** `git add <files listed in the task>` then `git commit -m "<type>(<scope>): <summary>"`.
