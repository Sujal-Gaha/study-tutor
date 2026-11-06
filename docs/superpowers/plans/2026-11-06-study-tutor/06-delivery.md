# Phase 6 — Demo, documentation and evaluation (Tasks 30–32)

Read `00-index.md` first. This phase depends on Tasks 1–29.

---

### Task 30: Scripted demo CLI and sample data

**Files:**
- Create: `apps/api/sample_data/demo_course.json`, `apps/api/sample_data/demo_profile.json`
- Create: `apps/api/src/study_tutor/demo.py`
- Modify: `Makefile` (`demo`, `demo-fake` targets; add both to `.PHONY`)
- Test: `apps/api/tests/test_demo.py`

**Interfaces:**
- Consumes: repositories, `TutorService`, `compile_tutor_graph`, `TutorContext`, `FakeCourse`, `FakeTutorModel`, `OllamaTutorModel`, `hash_password`, commands and events.
- Produces:
  - `demo.SAMPLE_DATA: Path` (`apps/api/sample_data`).
  - `demo.DemoScript(username, password, subject, goals, mcq_choice: int, short_answer: str)` with `DemoScript.from_json(path)`.
  - `demo.run_demo(settings: Settings, model: TutorModel, script: DemoScript, out: TextIO) -> None` (async). It runs part 1 (create the learner and profile if missing, start a session, stream the lesson, answer one question), closes every connection, reopens from disk, and runs part 2 (show the resume point, answer the remaining questions, finish, print progress).
  - `demo.main(argv: list[str] | None = None) -> int`, with flags `--fake`, `--data-dir PATH` and `--verbose` (INFO logging, so metrics lines go to stderr).

- [ ] **Step 1: Create the sample data**

`apps/api/sample_data/demo_profile.json`:

```json
{
  "username": "demo",
  "password": "demo password",
  "subject": "Python programming",
  "goals": "Write small scripts that automate spreadsheet chores",
  "mcq_choice": 0,
  "short_answer": "A variable is a name that refers to a value, so the program can reuse the correct value later."
}
```

`apps/api/sample_data/demo_course.json`:

```json
{
  "syllabus": {
    "topics": [
      {"title": "Variables", "summary": "Naming values and storing them for later use."},
      {"title": "Conditionals", "summary": "Choosing which code runs with if, elif and else."},
      {"title": "Loops", "summary": "Repeating work with for and while loops."},
      {"title": "Functions", "summary": "Packaging reusable steps behind a name."}
    ]
  },
  "lesson": "## Variables\n\nA **variable** is a name that refers to a value.\n\n```python\nrows = 120\nprint(rows * 2)\n```\n\nHere `rows` stores 120, and the program reuses it on the next line. Names may contain letters, digits and underscores, but cannot start with a digit.",
  "quiz": {
    "mcq": [
      {
        "kind": "mcq",
        "prompt": "What does `rows = 120` do?",
        "options": ["Stores 120 under the name rows", "Checks whether rows equals 120", "Prints 120", "Deletes rows"],
        "correct_index": 0,
        "option_rationales": [
          "Assignment binds the name to the value.",
          "Comparison uses ==, not =.",
          "Printing needs print().",
          "Deletion uses del."
        ],
        "explanation": "A single = assigns a value to a name."
      },
      {
        "kind": "mcq",
        "prompt": "Which of these is a valid variable name?",
        "options": ["2rows", "total_rows", "total-rows", "class"],
        "correct_index": 1,
        "option_rationales": [
          "Names cannot start with a digit.",
          "Letters, digits and underscores are allowed.",
          "Hyphens are not allowed in names.",
          "class is a reserved keyword."
        ],
        "explanation": "Names use letters, digits and underscores and cannot start with a digit."
      }
    ],
    "short_answer": {
      "kind": "short",
      "prompt": "Explain what a variable is in your own words.",
      "rubric": [
        {"description": "Says a variable is a name for a value"},
        {"description": "Mentions that the value can be used later"}
      ],
      "reference_answer": "A variable is a name that refers to a value so the program can use it later."
    }
  }
}
```

With `mcq_choice: 0`, the demo answers question 1 correctly and question 2 wrongly, which shows formative feedback for a mistake. The short answer contains "correct", so the fake model marks it as fully met.

- [ ] **Step 2: Write the failing test**

`apps/api/tests/test_demo.py`:

```python
import io
from pathlib import Path

import pytest
from pydantic import SecretStr

from study_tutor.config import Settings
from study_tutor.demo import SAMPLE_DATA, DemoScript, main, run_demo
from study_tutor.llm.fake import FakeCourse, FakeTutorModel


def demo_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        jwt_secret=SecretStr("x" * 40),
        database_path=str(tmp_path / "tutor.db"),
        checkpoint_path=str(tmp_path / "checkpoints.db"),
        chroma_path=str(tmp_path / "chroma"),
    )


async def test_demo_survives_a_restart(tmp_path: Path) -> None:
    out = io.StringIO()
    model = FakeTutorModel(FakeCourse.from_json(SAMPLE_DATA / "demo_course.json"))

    await run_demo(demo_settings(tmp_path), model, DemoScript.from_json(SAMPLE_DATA / "demo_profile.json"), out)

    text = out.getvalue()
    assert "Syllabus: Variables, Conditionals, Loops, Functions" in text
    assert "Resumed at question 2 of 3 with 1 answer already graded." in text
    assert "Not quite (0%)" in text and "Watch out:" in text
    assert "Session finished: learner_finished" in text
    assert "- Variables: 1 attempt, last score 67%" in text


def test_main_reports_missing_sample_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("study_tutor.demo.SAMPLE_DATA", tmp_path / "missing")
    assert main(["--fake", "--data-dir", str(tmp_path)]) == 1
    assert "could not load the demo sample data" in capsys.readouterr().err


def test_main_runs_twice_on_the_same_data(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--fake", "--data-dir", str(tmp_path)]) == 0
    assert main(["--fake", "--data-dir", str(tmp_path)]) == 0
    second = capsys.readouterr().out.split("Demo data kept in")[1]
    assert "Conditionals" in second
```

On the second run the learner and profile already exist. The first session finished, so a new one starts. Variables scored 67% (due tomorrow) and Conditionals is new, so the second session teaches Conditionals.

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/test_demo.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'study_tutor.demo'`.

- [ ] **Step 4: Implement**

`apps/api/src/study_tutor/demo.py`:

```python
"""Scripted end-to-end demo.

Runs one study session in two halves, with a simulated process restart in between, to show that the
checkpointed session and the learner's progress survive. Use --fake to run without Ollama.
"""

import argparse
import asyncio
import json
import logging
import sys
import tempfile
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self, TextIO

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from pydantic import SecretStr

from study_tutor.auth.passwords import hash_password
from study_tutor.clock import utc_now
from study_tutor.config import Settings
from study_tutor.db.database import Database
from study_tutor.db.learners import LearnerRepo
from study_tutor.db.profiles import ProfileRepo
from study_tutor.db.progress import ProgressRepo
from study_tutor.db.sessions import SessionRepo
from study_tutor.errors import AppError
from study_tutor.llm.fake import FakeCourse, FakeTutorModel
from study_tutor.llm.ollama import OllamaTutorModel
from study_tutor.llm.protocol import TutorModel
from study_tutor.logging_setup import configure_logging
from study_tutor.tutor.events import (
    DecisionEvent,
    ErrorEvent,
    FeedbackEvent,
    LessonDeltaEvent,
    QuestionEvent,
    SessionFinishedEvent,
    TopicCompleteEvent,
    TopicStartedEvent,
    TutorEventModel,
)
from study_tutor.tutor.graph import compile_tutor_graph
from study_tutor.tutor.nodes import TutorContext
from study_tutor.tutor.schemas import (
    AnswerCommand,
    DecisionCommand,
    MCAnswer,
    ShortAnswer,
    StartCommand,
)
from study_tutor.tutor.service import TutorService

SAMPLE_DATA = Path(__file__).resolve().parents[2] / "sample_data"

Say = Callable[[str], None]


@dataclass(frozen=True)
class DemoScript:
    username: str
    password: str
    subject: str
    goals: str
    mcq_choice: int
    short_answer: str

    @classmethod
    def from_json(cls, path: Path) -> Self:
        return cls(**json.loads(path.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class Runtime:
    learners: LearnerRepo
    profiles: ProfileRepo
    progress: ProgressRepo
    tutor: TutorService


@asynccontextmanager
async def open_runtime(settings: Settings, model: TutorModel) -> AsyncIterator[Runtime]:
    database = await Database.open(settings.database_path)
    try:
        async with AsyncSqliteSaver.from_conn_string(settings.checkpoint_path) as saver:
            await saver.setup()
            profiles, progress = ProfileRepo(database, utc_now), ProgressRepo(database, utc_now)
            sessions = SessionRepo(database, utc_now)
            context = TutorContext(
                model=model, profiles=profiles, progress=progress, sessions=sessions,
                clock=utc_now, max_topics_per_session=settings.max_topics_per_session,
            )
            tutor = TutorService(graph=compile_tutor_graph(saver), context=context, checkpointer=saver)
            yield Runtime(LearnerRepo(database, utc_now), profiles, progress, tutor)
    finally:
        await database.close()


def _show(event: TutorEventModel, say: Say, out: TextIO) -> None:
    match event:
        case TopicStartedEvent(topic=topic):
            say(f"\nTopic: {topic.title} ({topic.reason}, {topic.difficulty})\n")
        case LessonDeltaEvent(text=text):
            out.write(text)
        case QuestionEvent(index=index, total=total, question=question):
            say(f"\n\nQuestion {index + 1} of {total}: {question.prompt}")
            if question.kind == "mcq":
                for number, option in enumerate(question.options):
                    say(f"  {number}. {option}")
        case FeedbackEvent(feedback=feedback):
            verdict = "Correct" if feedback.correct else "Not quite"
            say(f"{verdict} ({round(feedback.score * 100)}%): {feedback.explanation}")
            if feedback.misconception:
                say(f"  Watch out: {feedback.misconception}")
            if feedback.hint:
                say(f"  Hint: {feedback.hint}")
        case TopicCompleteEvent(title=title, score=score, mastered=mastered):
            say(f"\nTopic complete: {title}, score {round(score * 100)}%{' (mastered)' if mastered else ''}")
        case DecisionEvent(next_topic=next_topic):
            say(f"Up next would be: {next_topic}")
        case SessionFinishedEvent(reason=reason):
            say(f"Session finished: {reason}")
        case ErrorEvent(detail=detail):
            raise AppError(detail)


async def _drive(rt: Runtime, learner_id: str, session_id: str, command: StartCommand | AnswerCommand | DecisionCommand,
                 say: Say, out: TextIO) -> None:
    async for event in await rt.tutor.advance(learner_id, session_id, command):
        _show(event, say, out)


async def _answer_current(rt: Runtime, learner_id: str, session_id: str, script: DemoScript,
                          say: Say, out: TextIO) -> None:
    view = await rt.tutor.view(learner_id, session_id)
    if not isinstance(view.prompt, QuestionEvent):
        return
    if view.prompt.question.kind == "mcq":
        say(f"> Answer: option {script.mcq_choice}")
        command = AnswerCommand(answer=MCAnswer(selected_index=script.mcq_choice))
    else:
        say(f"> Answer: {script.short_answer}")
        command = AnswerCommand(answer=ShortAnswer(text=script.short_answer))
    await _drive(rt, learner_id, session_id, command, say, out)


async def run_demo(settings: Settings, model: TutorModel, script: DemoScript, out: TextIO) -> None:
    def say(text: str = "") -> None:
        print(text, file=out)

    async with open_runtime(settings, model) as rt:
        learner = await rt.learners.get_by_username(script.username)
        if learner is None:
            learner = await rt.learners.create(script.username, hash_password(script.password))
        profile = await rt.profiles.get(learner.id)
        if profile is None:
            say(f"Drafting a syllabus for {script.subject}…")
            syllabus = await model.draft_syllabus(script.subject, script.goals)
            profile = await rt.profiles.create(
                learner.id, script.subject, script.goals, [(t.title, t.summary) for t in syllabus.topics]
            )
        say("Syllabus: " + ", ".join(t.title for t in profile.topics))

        session, resumed = await rt.tutor.start_or_resume(learner.id)
        say(f"\n=== Part 1: {'resuming' if resumed else 'starting'} session {session.id[:8]} ===")
        view = await rt.tutor.view(learner.id, session.id)
        if view.needs_start:
            await _drive(rt, learner.id, session.id, StartCommand(), say, out)
        await _answer_current(rt, learner.id, session.id, script, say, out)

    say("\n=== Simulated restart: every connection closed, reopening from disk ===")

    async with open_runtime(settings, model) as rt:
        view = await rt.tutor.view(learner.id, session.id)
        if isinstance(view.prompt, QuestionEvent):
            graded = len(view.feedback)
            say(f"Resumed at question {view.prompt.index + 1} of {view.prompt.total} "
                f"with {graded} answer{'s' if graded != 1 else ''} already graded.")
        while isinstance(view.prompt, QuestionEvent):
            await _answer_current(rt, learner.id, session.id, script, say, out)
            view = await rt.tutor.view(learner.id, session.id)
        if isinstance(view.prompt, DecisionEvent):
            await _drive(rt, learner.id, session.id, DecisionCommand(action="finish"), say, out)

        say("\n=== Progress ===")
        for topic in await rt.progress.list_topics(learner.id):
            if topic.attempts == 0:
                say(f"- {topic.title}: not started")
                continue
            attempts = f"{topic.attempts} attempt{'s' if topic.attempts != 1 else ''}"
            score = round((topic.last_score or 0) * 100)
            say(f"- {topic.title}: {attempts}, last score {score}%, next review {topic.due_at}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a scripted study session that survives a restart.")
    parser.add_argument("--fake", action="store_true", help="use the bundled sample course instead of Ollama")
    parser.add_argument("--data-dir", type=Path, help="where to keep the demo databases (default: a new temp dir)")
    parser.add_argument("--verbose", action="store_true", help="log metrics lines to stderr")
    args = parser.parse_args(argv)

    configure_logging("INFO" if args.verbose else "WARNING")
    data_dir: Path = args.data_dir or Path(tempfile.mkdtemp(prefix="study-tutor-demo-"))
    settings = Settings(
        jwt_secret=SecretStr("demo-only-secret-not-used-for-http-0000"),
        database_path=str(data_dir / "tutor.db"),
        checkpoint_path=str(data_dir / "checkpoints.db"),
        chroma_path=str(data_dir / "chroma"),
    )
    try:
        script = DemoScript.from_json(SAMPLE_DATA / "demo_profile.json")
        model: TutorModel = (
            FakeTutorModel(FakeCourse.from_json(SAMPLE_DATA / "demo_course.json"))
            if args.fake
            else OllamaTutorModel(settings)
        )
    except (OSError, ValueError, TypeError, KeyError) as exc:  # ValidationError and JSONDecodeError are ValueErrors
        print(f"Error: could not load the demo sample data in {SAMPLE_DATA}: {type(exc).__name__}", file=sys.stderr)
        return 1
    try:
        asyncio.run(run_demo(settings, model, script, sys.stdout))
    except AppError as exc:
        print(f"\nError: {exc.detail}", file=sys.stderr)
        return 1
    print(f"\nDemo data kept in {data_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

Add to the root `Makefile` (and to `.PHONY`):

```make
demo:
	cd $(API_DIR) && uv run python -m study_tutor.demo

demo-fake:
	cd $(API_DIR) && uv run python -m study_tutor.demo --fake
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest tests/test_demo.py -v && uv run mypy src && cd ../.. && make demo-fake`
Expected: tests PASS and mypy is clean. `make demo-fake` prints the syllabus, the streamed lesson, three questions with feedback, the restart banner, "Resumed at question 2 of 3…" and a progress list.

- [ ] **Step 6: Commit**

```bash
git add Makefile apps/api/sample_data apps/api/src/study_tutor/demo.py apps/api/tests/test_demo.py
git commit -m "feat(api): scripted restart-surviving demo with sample data"
```

---

### Task 31: Architecture document and README

**Files:**
- Create: `docs/architecture.md`
- Modify: `README.md` (full rewrite)
- Test: `apps/api/tests/test_docs.py`

**Interfaces:**
- Consumes: the graph node names (Task 11), `make` targets, env vars (Task 1, Task 26), endpoints (Tasks 13–16, 28).
- Produces: documentation only. A test keeps the graph diagram, env-var table and endpoint list in sync with the code.

- [ ] **Step 1: Write the failing test**

`apps/api/tests/test_docs.py`:

```python
from pathlib import Path

from study_tutor.config import Settings
from study_tutor.openapi import build_schema
from study_tutor.tutor.graph import build_tutor_graph

ROOT = Path(__file__).parents[3]


def test_architecture_doc_lists_every_graph_node() -> None:
    doc = (ROOT / "docs" / "architecture.md").read_text()
    for node in build_tutor_graph().nodes:
        assert node in doc, node


def test_readme_documents_every_setting_and_endpoint() -> None:
    readme = (ROOT / "README.md").read_text()
    for field in Settings.model_fields:
        assert f"TUTOR_{field.upper()}" in readme, field
    for path in build_schema()["paths"]:
        assert path in readme, path
```

(`Path(__file__).parents[3]` from `apps/api/tests/test_docs.py` is the repo root.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest tests/test_docs.py -v`
Expected: FAIL. `docs/architecture.md` does not exist, and the README lacks the settings.

- [ ] **Step 3: Write `docs/architecture.md`**

````markdown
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
| `pick_topic` | Runs `recommend_next` (due reviews → new topics → weakest unmastered), skipping topics already studied this session; sets difficulty and past misconceptions |
| `retrieve` | Searches the learner's Chroma collection for the topic (no-op without documents) |
| `teach` | Streams a Markdown lesson (`lesson_delta` events) adapted to difficulty, misconceptions and sources |
| `make_quiz` | Drafts 2 multiple-choice + 1 short-answer question (validated, retried) |
| `ask` | `interrupt()` with the public question; resumes with the learner's answer |
| `evaluate` | Multiple choice is graded in code; short answers by the model against the rubric. Emits formative feedback |
| `record_progress` | Idempotently stores scores, misconceptions and the SM-2 schedule; computes the next topic |
| `decide` | `interrupt()` asking to continue or finish |
| `finish` | Marks the session finished and emits `session_finished` |

Loops terminate. The question loop runs exactly 3 times per topic. The topic loop is bounded by `TUTOR_MAX_TOPICS_PER_SESSION` and by never repeating a topic within a session. `recursion_limit=200` is a backstop.

## One `advance` call

```mermaid
sequenceDiagram
  participant UI as React StudyPage
  participant API as POST /api/sessions/{id}/advance
  participant S as TutorService
  participant G as LangGraph
  UI->>API: {"kind":"answer","answer":{...}}
  API->>S: advance(learner, session, command)
  S->>G: aget_state (validate command vs pending interrupt)
  S-->>API: 409/422 JSON if invalid (before streaming)
  S->>G: astream(Command(resume=answer), stream_mode=[custom, updates])
  G-->>UI: data: {"event":"feedback",...}
  G-->>UI: data: {"event":"question",...}  (next interrupt)
```

## Learner isolation

- The learner id comes only from the verified, httpOnly session cookie.
- Every repository query filters by `learner_id`. A foreign session or document returns 404.
- Graph thread ids are derived on the server from the learner id and an owned session id.
- Each learner has their own Chroma collection (`learner-<id>`).
- Tests: `tests/api/test_isolation.py`, `tests/api/test_documents.py::test_documents_are_private`.

## Persistence and restart

The checkpointer writes after every graph step. Restarting the API and calling `GET /api/sessions/{id}` returns the same lesson, feedback and pending question. `tests/api/test_restart.py` and `make demo-fake` both demonstrate this.
````

- [ ] **Step 4: Rewrite `README.md`**

Replace the skeleton README with these sections, in this order:

1. **Title and one-paragraph overview**: what the tutor does, in a few sentences.
2. **Features**: learner accounts; drafted syllabus; streamed lessons; 2 MCQ + 1 short-answer quiz per topic with rubric feedback (explanation, misconception, hint, model answer); SM-2 spaced repetition; next-topic recommendation; resume after reload or restart; reset, start over and delete account; document-grounded lessons with sources.
3. **Prerequisites**: uv, Node 24+, pnpm 11+, Ollama, `ollama pull qwen3:4b` and `ollama pull nomic-embed-text`.
4. **Quick start**: `make setup`, `make dev`, open `http://localhost:5173`, and `make dev API_PORT=8010` when port 8000 is busy.
5. **Demo**: `make demo-fake` (no Ollama needed) and `make demo` (real model). Paste the first ~30 lines of real `make demo-fake` output under **Sample input/output**: run the command and copy the output verbatim.
6. **Configuration**: a table with one row per `Settings` field: `TUTOR_OLLAMA_BASE_URL`, `TUTOR_OLLAMA_MODEL`, `TUTOR_LLM_TIMEOUT_SECONDS`, `TUTOR_LLM_MAX_RETRIES`, `TUTOR_DATABASE_PATH`, `TUTOR_CHECKPOINT_PATH`, `TUTOR_JWT_SECRET`, `TUTOR_JWT_TTL_MINUTES`, `TUTOR_COOKIE_SECURE`, `TUTOR_CORS_ORIGINS`, `TUTOR_MAX_TOPICS_PER_SESSION`, `TUTOR_EMBEDDING_MODEL`, `TUTOR_CHROMA_PATH`, `TUTOR_MAX_UPLOAD_MB`. Columns: variable, default, purpose. Defaults are copied from `config.py`.
7. **Architecture**: two sentences plus a link to `docs/architecture.md`.
8. **API**: a table of every path from the OpenAPI schema: `/api/health`, `/api/auth/register`, `/api/auth/login`, `/api/auth/logout`, `/api/auth/me`, `/api/profile`, `/api/progress`, `/api/sessions`, `/api/sessions/{session_id}`, `/api/sessions/{session_id}/advance`, `/api/account`, `/api/documents`, `/api/documents/{document_id}`. Include the method(s) and a one-line purpose. Mention that interactive docs are served at `http://127.0.0.1:8000/docs`.
9. **Testing**: `make test`, `make lint`, `make typecheck`, `make api-types`. Note that tests use a fake model and fake embeddings, so they need no Ollama.
10. **Project layout**: the tree from the current README, extended with `features/` and `sample_data/`.
11. **Metrics and privacy**: what `study_tutor.metrics` and `study_tutor.http` log, and what is never logged.
12. **Troubleshooting**: "The tutor model is unavailable" → start Ollama or pull the model. Port 8000 busy → `API_PORT`. "already working on a request" → wait or reload. Resetting all local data → stop the server and delete `apps/api/data/`.
13. **Limitations**: single API process (per-session locks are in memory); answers are graded by a small local model; set `TUTOR_COOKIE_SECURE=true` behind HTTPS; there is no rate limiting on login.
14. **Evaluation**: a link to `docs/evaluation.md`.

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest tests/test_docs.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add README.md docs/architecture.md apps/api/tests/test_docs.py
git commit -m "docs: architecture, README with setup, demo, configuration and API"
```

---

### Task 32: Evaluation with the real model, clean-install check, final gate

**Files:**
- Create: `docs/evaluation.md`
- Test: none new (the full suite plus a clean-install run)

**Interfaces:**
- Consumes: `make demo`, `--verbose` metrics lines (`{"operation", "outcome", "latency_ms", "llm_calls", "llm_retries", "llm_failures", …}`).
- Produces: the evaluation note required by the brief.

- [ ] **Step 1: Collect real-model metrics**

With Ollama running and `qwen3:4b` pulled, run the demo three times with fresh data:

```bash
cd apps/api
for run in 1 2 3; do uv run python -m study_tutor.demo --verbose 2>> ../../docs/eval-metrics.log | tee -a ../../docs/eval-output.log; done
grep -h '"operation"' ../../docs/eval-metrics.log | sed 's/.*study_tutor.metrics //' > ../../docs/eval-metrics.jsonl
uv run python - <<'EOF'
import json, statistics
from collections import defaultdict
rows = [json.loads(line) for line in open("../../docs/eval-metrics.jsonl")]
by_op = defaultdict(list)
for row in rows:
    by_op[row["operation"]].append(row)
print("| Operation | Runs | Median latency (ms) | Max latency (ms) | Retries | Failures |")
print("|---|---|---|---|---|---|")
for op, items in sorted(by_op.items()):
    latencies = [r["latency_ms"] for r in items]
    print(f"| {op} | {len(items)} | {statistics.median(latencies):.0f} | {max(latencies):.0f} | "
          f"{sum(r['llm_retries'] for r in items)} | {sum(r['outcome'] != 'ok' for r in items)} |")
EOF
```

Expected: a Markdown table on stdout. Copy it into the note. Then delete the three scratch files (`docs/eval-metrics.log`, `docs/eval-metrics.jsonl`, `docs/eval-output.log`). They contain lesson text and must not be committed.

- [ ] **Step 2: Write `docs/evaluation.md`**

Use exactly these sections. Fill every one from the runs above and from the manual checks in Tasks 25 and 29. Write what was actually observed; if something was not observed, say so.

```markdown
# Evaluation

## Setup
Model, Ollama version, machine (CPU/GPU, RAM), date, number of demo runs.

## Results
<the metrics table from Step 1>

## What worked
At least three concrete observations, e.g. restart/resume behaviour, structured-output validity rate,
feedback quality on the wrong multiple-choice answer, isolation tests.

## What failed or was weak
Every retry or failure seen in the table, with the operation and (if visible) why: invalid JSON shape,
rubric count mismatch, timeout, slow first token. Include any UX problem noticed in the manual checks.

## What I would improve
At least three changes, each tied to a failure or weakness above (e.g. a larger model for grading,
response caching, a token-budgeted lesson prompt, rate limiting on login, multi-process session locks).
```

- [ ] **Step 3: Clean-install check**

Run (repo root, with everything committed):

```bash
rm -rf /tmp/study-tutor-clean && git clone . /tmp/study-tutor-clean
cd /tmp/study-tutor-clean && make setup && make lint typecheck test && make demo-fake
```

Expected: setup succeeds, every check passes, and the demo prints "Resumed at question 2 of 3 with 1 answer already graded." This confirms the acceptance criterion "a clean installation can run the demo from documented commands". If any step needs a command that the README does not document, fix the README and re-run.

- [ ] **Step 4: Final gate and commit**

Run (repo root): `make lint typecheck test`
Expected: PASS.

```bash
git add docs/evaluation.md README.md
git commit -m "docs: evaluation note from real-model runs"
```
