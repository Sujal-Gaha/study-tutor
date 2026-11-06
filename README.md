# Study Tutor

An AI study tutor that remembers each learner's progress across sessions and adapts lessons and practice questions to what they have shown they understand. LangGraph drives the tutoring flow on a local Ollama model; a React UI talks to it through a FastAPI backend.

> Status: monorepo skeleton. The tutoring engine is planned in `docs/superpowers/plans/`.

## Layout

```
apps/
  api/            Python 3.13 · uv · FastAPI · LangGraph · SQLite
  web/            React 19 · TypeScript · Vite · Tailwind CSS · TanStack Query
packages/
  api-types/      TypeScript types generated from the API's OpenAPI schema
docs/             Design specs and implementation plans
Makefile          One entry point for setup, dev, test, lint
```

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (installs Python 3.13 for you)
- Node.js 24+ and pnpm 11+
- [Ollama](https://ollama.com/) with a chat model pulled: `ollama pull qwen3:4b`

## Setup

```sh
make setup        # uv sync, pnpm install, creates apps/api/.env from .env.example
```

Configuration lives in `apps/api/.env`; see `apps/api/.env.example` for every variable.

## Run

```sh
make dev          # API on http://127.0.0.1:8000, UI on http://localhost:5173
```

The Vite dev server proxies `/api/*` to the backend, so the browser only talks to one origin. If port 8000 is taken, run `make dev API_PORT=8010`.

## Test and check

```sh
make test         # pytest + vitest
make lint         # ruff + oxlint
make typecheck    # mypy --strict + tsc
make api-types    # regenerate packages/api-types after changing API schemas
```
