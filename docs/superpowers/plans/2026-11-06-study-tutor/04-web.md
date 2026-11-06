# Phase 4 — React UI (Tasks 18–25)

Read `00-index.md` first. This phase depends on Task 17 (generated API types). All paths are relative to `apps/web/` unless they start with the repo root.

Frontend conventions:
- `verbatimModuleSyntax` is on, so type-only imports must use `import type`. `erasableSyntaxOnly` is on, so there are no enums and no constructor parameter properties.
- Imports inside `src` keep the `.ts`/`.tsx` extension (`allowImportingTsExtensions` is already set).
- Every network call goes through `src/api`. Components never call `fetch` directly.
- Tests use MSW 3 (`src/test/server.ts`) with `onUnhandledFrame: 'error'`, so every request a test triggers needs a handler. Default handlers cover `/api/health` and `/api/auth/me` (plus `/api/progress` from Task 22).
- Testing Library's `getByText` matches an element's own text nodes only. When text is split across child elements (e.g. `<p>Up next: <span>X</span></p>`), assert with `toHaveTextContent` on a container found by role or test id.

---

### Task 18: API client, SSE reader and test infrastructure

**Files:**
- Modify: `apps/web/package.json` (dependencies, via pnpm)
- Create: `src/api/http.ts`, `src/api/types.ts`, `src/api/sse.ts`
- Modify: `src/api/client.ts`, `src/App.tsx` (import change only)
- Create: `src/test/server.ts`, `src/test/handlers.ts`, `src/test/fixtures.ts`, `src/test/sse.ts`
- Modify: `src/test-setup.ts`
- Test: `src/api/http.test.ts`, `src/api/sse.test.ts`

**Interfaces:**
- Consumes: `@study-tutor/api-types` (`components["schemas"]`).
- Produces:
  - `http.ts`: `class ApiError extends Error { status: number; code: string }`, `isUnauthorized(error: unknown): boolean`, `toApiError(response: Response): Promise<ApiError>`, `apiFetch<T>(path: string, init?: RequestInit): Promise<T>`, `apiUrl(path: string): string`.
  - `types.ts`: aliases `HealthResponse, LearnerOut, ProfileOut, TopicOut, ProgressOut, TopicProgressOut, RecommendationOut, SessionStartOut, SessionView, AnswerFeedback, TopicPublic, SourceRef, QuestionEvent, DecisionEvent, TopicCompleteEvent, SessionFinishedEvent, TutorEvent, PromptEvent, AdvanceCommand, Answer, QuestionPublic, TopicReason, FinishReason`.
  - `client.ts`: `api` object with `health, me, register, login, logout, getProfile, createProfile, getProgress, resetProgress(scope), deleteAccount(password), startSession, getSession(id)`.
  - `sse.ts`: `readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<{ event: string; data: string }>`, `advanceSession(sessionId: string, command: AdvanceCommand, signal?: AbortSignal): AsyncGenerator<TutorEvent>`.
  - Test helpers: `server` (MSW, default handlers), `fixtures` (`learner`, `profile`, `progress`, `questionEvent`, `sessionView`, …), `sseResponse(events)`.

- [ ] **Step 1: Install dependencies**

Run (repo root):

```bash
pnpm --filter @study-tutor/web add react-router@^8 react-markdown
pnpm --filter @study-tutor/web add -D msw@^3
```

Expected: `apps/web/package.json` lists `react-router` 8.x, `react-markdown` and `msw` 3.x. Do not use MSW 2: its postinstall script makes `pnpm install` exit with `ERR_PNPM_IGNORED_BUILDS` under pnpm 11, which breaks `make setup`. MSW 3 renamed `onUnhandledRequest` to `onUnhandledFrame`.

- [ ] **Step 2: Write test infrastructure**

`src/test/server.ts`:

```ts
import { setupServer } from 'msw/node'
import { defaultHandlers } from './handlers.ts'

export const server = setupServer(...defaultHandlers)
```

`src/test/fixtures.ts`:

```ts
import type {
  AnswerFeedback,
  DecisionEvent,
  LearnerOut,
  ProfileOut,
  ProgressOut,
  QuestionEvent,
  SessionView,
  TopicPublic,
} from '../api/types.ts'

export const learner: LearnerOut = { id: 'L1', username: 'ada', has_profile: true }

export const profile: ProfileOut = {
  subject: 'Python',
  goals: 'Automate small tasks',
  topics: [
    { id: 'T1', position: 0, title: 'Variables', summary: 'Naming values for later use.' },
    { id: 'T2', position: 1, title: 'Conditionals', summary: 'Choosing which code runs.' },
    { id: 'T3', position: 2, title: 'Loops', summary: 'Repeating work with loops.' },
  ],
}

export const progress: ProgressOut = {
  subject: 'Python',
  mastered_count: 1,
  total_topics: 3,
  recommendation: { topic_id: 'T2', title: 'Conditionals', reason: 'new' },
  topics: [
    {
      topic_id: 'T1', position: 0, title: 'Variables', summary: 'Naming values for later use.',
      attempts: 1, last_score: 1, best_score: 1, mastered: true,
      due_at: '2026-11-07T12:00:00+00:00', last_studied_at: '2026-11-06T12:00:00+00:00',
      review_due: false, misconceptions: [],
    },
    {
      topic_id: 'T2', position: 1, title: 'Conditionals', summary: 'Choosing which code runs.',
      attempts: 0, last_score: null, best_score: null, mastered: false,
      due_at: null, last_studied_at: null, review_due: false, misconceptions: [],
    },
    {
      topic_id: 'T3', position: 2, title: 'Loops', summary: 'Repeating work with loops.',
      attempts: 1, last_score: 0.33, best_score: 0.33, mastered: false,
      due_at: '2026-11-05T12:00:00+00:00', last_studied_at: '2026-11-04T12:00:00+00:00',
      review_due: true, misconceptions: ['Thinks range(3) includes 3'],
    },
  ],
}

export const topic: TopicPublic = {
  topic_id: 'T1', title: 'Variables', summary: 'Naming values for later use.', position: 0,
  reason: 'new', difficulty: 'intro', is_review: false,
}

export const mcqEvent: QuestionEvent = {
  event: 'question', index: 0, total: 3,
  question: { kind: 'mcq', prompt: 'What does count = 3 do?', options: ['Stores 3', 'Compares', 'Prints', 'Deletes'] },
}

export const shortEvent: QuestionEvent = {
  event: 'question', index: 2, total: 3,
  question: { kind: 'short', prompt: 'Explain a variable.', criteria: ['Names a value', 'Used later'] },
}

export const decisionEvent: DecisionEvent = {
  event: 'decision', completed_topic: 'Variables', next_topic: 'Conditionals', next_reason: 'new',
}

export const correctFeedback: AnswerFeedback = {
  question_index: 0, kind: 'mcq', score: 1, correct: true,
  explanation: 'A single = assigns a value.', misconception: null, hint: null, criteria: [],
  correct_answer: 'Stores 3',
}

export const wrongShortFeedback: AnswerFeedback = {
  question_index: 2, kind: 'short', score: 0.5, correct: false,
  explanation: 'You named the value but not why it is stored.',
  misconception: 'Thinks variables are copies of values',
  hint: 'Think about using the value later.',
  criteria: [
    { criterion: 'Names a value', met: true, comment: 'Good.' },
    { criterion: 'Used later', met: false, comment: 'Missing.' },
  ],
  correct_answer: 'A name that refers to a value so it can be used later.',
}

export function sessionView(overrides: Partial<SessionView> = {}): SessionView {
  return {
    session_id: 'S1', status: 'active', topic: null, sources: [], lesson: '', feedback: [],
    prompt: null, needs_start: true, finished_reason: null, ...overrides,
  }
}
```

`src/test/handlers.ts`:

```ts
import { http, HttpResponse } from 'msw'
import { learner } from './fixtures.ts'

export const defaultHandlers = [
  http.get('/api/health', () => HttpResponse.json({ status: 'ok', model: 'qwen3:4b' })),
  http.get('/api/auth/me', () => HttpResponse.json(learner)),
]
```

`src/test/sse.ts`:

```ts
import { HttpResponse } from 'msw'
import type { TutorEvent } from '../api/types.ts'

export function sseResponse(events: TutorEvent[]): HttpResponse<string> {
  const body = events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join('')
  return new HttpResponse(body, { headers: { 'Content-Type': 'text/event-stream' } })
}
```

Replace `src/test-setup.ts`:

```ts
import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterAll, afterEach, beforeAll, vi } from 'vitest'
import { server } from './test/server.ts'

// jsdom does not implement modal dialogs.
if (typeof HTMLDialogElement !== 'undefined' && !HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.open = true
  }
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.open = false
  }
}

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
afterEach(() => {
  cleanup()
  server.resetHandlers()
  vi.restoreAllMocks()
})
afterAll(() => server.close())
```

- [ ] **Step 3: Write the failing tests**

`src/api/http.test.ts`:

```ts
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { server } from '../test/server.ts'
import { ApiError, apiFetch, isUnauthorized } from './http.ts'

test('returns parsed JSON', async () => {
  await expect(apiFetch('/api/health')).resolves.toEqual({ status: 'ok', model: 'qwen3:4b' })
})

test('turns the error envelope into an ApiError', async () => {
  server.use(http.get('/api/profile', () =>
    HttpResponse.json({ detail: 'No study profile yet.', code: 'not_found' }, { status: 404 })))

  const error = await apiFetch('/api/profile').catch((e: unknown) => e)

  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ status: 404, code: 'not_found', message: 'No study profile yet.' })
})

test('falls back to a generic message for non-JSON errors', async () => {
  server.use(http.get('/api/progress', () => new HttpResponse('Bad gateway', { status: 502 })))

  await expect(apiFetch('/api/progress')).rejects.toMatchObject({
    status: 502, message: 'Something went wrong. Please try again.',
  })
})

test('reports network failures clearly', async () => {
  server.use(http.get('/api/progress', () => HttpResponse.error()))

  await expect(apiFetch('/api/progress')).rejects.toMatchObject({ status: 0, code: 'network_error' })
})

test('returns undefined for 204 responses', async () => {
  server.use(http.post('/api/auth/logout', () => new HttpResponse(null, { status: 204 })))
  await expect(apiFetch('/api/auth/logout', { method: 'POST' })).resolves.toBeUndefined()
})

test('isUnauthorized', () => {
  expect(isUnauthorized(new ApiError(401, 'unauthorized', 'x'))).toBe(true)
  expect(isUnauthorized(new ApiError(404, 'not_found', 'x'))).toBe(false)
  expect(isUnauthorized(new Error('x'))).toBe(false)
})
```

`src/api/sse.test.ts`:

```ts
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { mcqEvent } from '../test/fixtures.ts'
import { server } from '../test/server.ts'
import { sseResponse } from '../test/sse.ts'
import { ApiError } from './http.ts'
import { advanceSession, readSse } from './sse.ts'

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder()
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
}

async function collect<T>(iterable: AsyncIterable<T>): Promise<T[]> {
  const items: T[] = []
  for await (const item of iterable) items.push(item)
  return items
}

test('reassembles events split across chunks and ignores comments', async () => {
  const messages = await collect(readSse(streamOf([
    ': keep-alive\n\nda', 'ta: {"a":1}\n', '\nevent: custom\ndata: line1\ndata: line2\r\n\r\n', 'data: tail',
  ])))

  expect(messages).toEqual([
    { event: 'message', data: '{"a":1}' },
    { event: 'custom', data: 'line1\nline2' },
    { event: 'message', data: 'tail' },
  ])
})

test('advanceSession yields typed tutor events', async () => {
  server.use(http.post('/api/sessions/S1/advance', async ({ request }) => {
    expect(await request.json()).toEqual({ kind: 'start' })
    return sseResponse([{ event: 'lesson_delta', text: 'Hi ' }, mcqEvent])
  }))

  const events = await collect(advanceSession('S1', { kind: 'start' }))

  expect(events).toEqual([{ event: 'lesson_delta', text: 'Hi ' }, mcqEvent])
})

test('advanceSession throws ApiError for JSON error responses', async () => {
  server.use(http.post('/api/sessions/S1/advance', () =>
    HttpResponse.json({ detail: 'Already working.', code: 'conflict' }, { status: 409 })))

  const error = await collect(advanceSession('S1', { kind: 'start' })).catch((e: unknown) => e)

  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ status: 409, message: 'Already working.' })
})
```

- [ ] **Step 4: Run tests to verify they fail**

Run: `pnpm --filter @study-tutor/web test -- src/api`
Expected: FAIL. Imports of `./http.ts` and `./sse.ts` cannot be resolved.

- [ ] **Step 5: Implement**

`src/api/http.ts`:

```ts
const GENERIC_MESSAGE = 'Something went wrong. Please try again.'
const NETWORK_MESSAGE = 'Cannot reach the tutor API. Is the server running?'

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

export function isUnauthorized(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401
}

export function networkError(): ApiError {
  return new ApiError(0, 'network_error', NETWORK_MESSAGE)
}

/** Absolute URL on the current origin (the Vite dev server proxies /api to the backend). */
export function apiUrl(path: string): string {
  return new URL(path, window.location.origin).toString()
}

export async function toApiError(response: Response): Promise<ApiError> {
  let body: unknown = null
  try {
    body = await response.json()
  } catch {
    // Not JSON (e.g. a proxy error page).
  }
  if (body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string') {
    const code = 'code' in body && typeof body.code === 'string' ? body.code : 'http_error'
    return new ApiError(response.status, code, body.detail)
  }
  return new ApiError(response.status, 'http_error', GENERIC_MESSAGE)
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  // JSON bodies are strings; FormData uploads must let the browser set the multipart boundary.
  if (typeof init.body === 'string' && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  let response: Response
  try {
    response = await fetch(apiUrl(path), { credentials: 'same-origin', ...init, headers })
  } catch {
    throw networkError()
  }
  if (!response.ok) throw await toApiError(response)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}
```

`src/api/types.ts`:

```ts
import type { components } from '@study-tutor/api-types'

type Schemas = components['schemas']

export type HealthResponse = Schemas['HealthResponse']
export type LearnerOut = Schemas['LearnerOut']
export type ProfileOut = Schemas['ProfileOut']
export type TopicOut = Schemas['TopicOut']
export type ProgressOut = Schemas['ProgressOut']
export type TopicProgressOut = Schemas['TopicProgressOut']
export type RecommendationOut = Schemas['RecommendationOut']
export type TopicReason = RecommendationOut['reason']
export type SessionStartOut = Schemas['SessionStartOut']
export type SessionView = Schemas['SessionView']
export type AnswerFeedback = Schemas['AnswerFeedback']
export type TopicPublic = Schemas['TopicPublic']
export type SourceRef = Schemas['SourceRef']
export type QuestionEvent = Schemas['QuestionEvent']
export type DecisionEvent = Schemas['DecisionEvent']
export type TopicCompleteEvent = Schemas['TopicCompleteEvent']
export type SessionFinishedEvent = Schemas['SessionFinishedEvent']
export type FinishReason = SessionFinishedEvent['reason']
export type QuestionPublic = Schemas['MCQuestionPublic'] | Schemas['ShortAnswerQuestionPublic']
export type PromptEvent = QuestionEvent | DecisionEvent
export type TutorEvent =
  | Schemas['TopicStartedEvent']
  | Schemas['LessonDeltaEvent']
  | QuestionEvent
  | Schemas['FeedbackEvent']
  | TopicCompleteEvent
  | DecisionEvent
  | SessionFinishedEvent
  | Schemas['ErrorEvent']
export type Answer = Schemas['MCAnswer'] | Schemas['ShortAnswer']
export type AdvanceCommand = Schemas['StartCommand'] | Schemas['AnswerCommand'] | Schemas['DecisionCommand']
```

`src/api/client.ts`:

```ts
import { apiFetch } from './http.ts'
import type {
  HealthResponse,
  LearnerOut,
  ProfileOut,
  ProgressOut,
  SessionStartOut,
  SessionView,
} from './types.ts'

const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) })

export const api = {
  health: () => apiFetch<HealthResponse>('/api/health'),
  me: () => apiFetch<LearnerOut>('/api/auth/me'),
  register: (username: string, password: string) =>
    apiFetch<LearnerOut>('/api/auth/register', { method: 'POST', ...json({ username, password }) }),
  login: (username: string, password: string) =>
    apiFetch<LearnerOut>('/api/auth/login', { method: 'POST', ...json({ username, password }) }),
  logout: () => apiFetch<void>('/api/auth/logout', { method: 'POST' }),
  getProfile: () => apiFetch<ProfileOut>('/api/profile'),
  createProfile: (subject: string, goals: string) =>
    apiFetch<ProfileOut>('/api/profile', { method: 'PUT', ...json({ subject, goals }) }),
  getProgress: () => apiFetch<ProgressOut>('/api/progress'),
  resetProgress: (scope: 'progress' | 'all') =>
    apiFetch<void>(`/api/progress?scope=${scope}`, { method: 'DELETE' }),
  deleteAccount: (password: string) => apiFetch<void>('/api/account', { method: 'DELETE', ...json({ password }) }),
  startSession: () => apiFetch<SessionStartOut>('/api/sessions', { method: 'POST' }),
  getSession: (sessionId: string) => apiFetch<SessionView>(`/api/sessions/${encodeURIComponent(sessionId)}`),
}
```

In `src/App.tsx`, replace `import { getHealth } from './api/client.ts'` with `import { api } from './api/client.ts'`, and `queryFn: getHealth` with `queryFn: api.health`. (Task 19 deletes this file.)

`src/api/sse.ts`:

```ts
import { ApiError, apiUrl, networkError, toApiError } from './http.ts'
import type { AdvanceCommand, TutorEvent } from './types.ts'

export interface SseMessage {
  event: string
  data: string
}

function parseBlock(block: string): SseMessage | null {
  let event = 'message'
  const data: string[] = []
  for (const line of block.split('\n')) {
    if (line === '' || line.startsWith(':')) continue
    const colon = line.indexOf(':')
    const field = colon === -1 ? line : line.slice(0, colon)
    let value = colon === -1 ? '' : line.slice(colon + 1)
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'event') event = value
    else if (field === 'data') data.push(value)
  }
  return data.length > 0 ? { event, data: data.join('\n') } : null
}

export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<SseMessage> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        const message = parseBlock(buffer.slice(0, boundary))
        buffer = buffer.slice(boundary + 2)
        if (message) yield message
        boundary = buffer.indexOf('\n\n')
      }
    }
    const tail = parseBlock(buffer + decoder.decode())
    if (tail) yield tail
  } finally {
    reader.releaseLock()
  }
}

export async function* advanceSession(
  sessionId: string,
  command: AdvanceCommand,
  signal?: AbortSignal,
): AsyncGenerator<TutorEvent> {
  let response: Response
  try {
    response = await fetch(apiUrl(`/api/sessions/${encodeURIComponent(sessionId)}/advance`), {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify(command),
      signal,
    })
  } catch {
    if (signal?.aborted) return
    throw networkError()
  }
  if (!response.ok) throw await toApiError(response)
  if (!response.body) throw new ApiError(0, 'stream_error', 'The tutor response could not be read.')
  for await (const message of readSse(response.body)) {
    yield JSON.parse(message.data) as TutorEvent
  }
}
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `pnpm --filter @study-tutor/web test && pnpm --filter @study-tutor/web typecheck && pnpm --filter @study-tutor/web lint`
Expected: PASS. The existing `App.test.tsx` still passes because it stubs `fetch` before MSW sees the request.

- [ ] **Step 7: Commit**

```bash
git add apps/web pnpm-lock.yaml
git commit -m "feat(web): typed API client, SSE reader and MSW test setup"
```

---

### Task 19: UI kit, query client, app shell and routing

**Files:**
- Create: `src/components/ui/Button.tsx`, `TextField.tsx`, `TextArea.tsx`, `Alert.tsx`, `ConfirmDialog.tsx`
- Create: `src/lib/format.ts`, `src/lib/labels.ts`
- Create: `src/app/queryKeys.ts`, `src/app/queryClient.ts`, `src/app/useMe.ts`, `src/app/RequireAuth.tsx`, `src/app/Layout.tsx`, `src/app/NotFoundPage.tsx`, `src/app/routes.tsx`
- Create: `src/test/render.tsx`
- Modify: `src/main.tsx`, `src/index.css`
- Delete: `src/App.tsx`, `src/App.test.tsx`
- Test: `src/app/RequireAuth.test.tsx`, `src/components/ui/ConfirmDialog.test.tsx`, `src/lib/format.test.ts`

**Interfaces:**
- Consumes: `api`, `ApiError`, `isUnauthorized` (Task 18).
- Produces:
  - UI: `Button({ variant?: 'primary'|'secondary'|'danger', loading?: boolean, ...buttonProps })`, `TextField({ label, error?, hint?, ...inputProps })`, `TextArea({ label, error?, hint?, ...textareaProps })`, `Alert({ tone?: 'error'|'info'|'success', title?, children?, action? })`, `ConfirmDialog({ open, title, children, confirmLabel, pending?, confirmDisabled?, onConfirm, onCancel })`.
  - `format.ts`: `formatDate(iso: string): string` (`en`, medium style, e.g. "Nov 7, 2026"), `formatPercent(score: number): string`.
  - `labels.ts`: `REASON_LABELS: Record<TopicReason, string>`, `FINISH_MESSAGES: Record<FinishReason, string>`.
  - `queryKeys` (`me`, `health`, `profile`, `progress`, `session(id)`), `createQueryClient({ retry?: boolean }) -> QueryClient` (a 401 anywhere sets `me` to `null`), `useMe()` (`LearnerOut | null`).
  - `RequireAuth` (no learner → `/login` with `state.from`; no profile → `/onboarding`), `Layout` (header nav + logout + footer model name), `NotFoundPage`.
  - `routes.tsx`: `export const routes: RouteObject[]`. Each later task adds its pages here.
  - `src/test/render.tsx`: `renderApp(route: string)` → `{ router, queryClient, user }`; `renderWithRoutes(routes, route)` for isolated route trees.

- [ ] **Step 1: Write the failing tests**

`src/test/render.tsx`:

```tsx
import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, type RouteObject } from 'react-router'
import { createQueryClient } from '../app/queryClient.ts'
import { routes } from '../app/routes.tsx'

export function renderWithRoutes(routeTree: RouteObject[], route: string) {
  const queryClient = createQueryClient({ retry: false })
  const router = createMemoryRouter(routeTree, { initialEntries: [route] })
  const user = userEvent.setup()
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return { router, queryClient, user }
}

export function renderApp(route: string) {
  return renderWithRoutes(routes, route)
}
```

`src/app/RequireAuth.test.tsx`:

```tsx
import { screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { learner } from '../test/fixtures.ts'
import { renderWithRoutes } from '../test/render.tsx'
import { server } from '../test/server.ts'
import { Layout } from './Layout.tsx'
import { RequireAuth } from './RequireAuth.tsx'

const tree = [
  { path: '/login', element: <p>login page</p> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <Layout />,
        children: [
          { path: '/dashboard', element: <p>dashboard content</p> },
          { path: '/onboarding', element: <p>onboarding content</p> },
        ],
      },
    ],
  },
]

test('redirects anonymous visitors to login', async () => {
  server.use(http.get('/api/auth/me', () =>
    HttpResponse.json({ detail: 'Please log in to continue.', code: 'unauthorized' }, { status: 401 })))

  const { router } = renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByText('login page')).toBeInTheDocument()
  expect(router.state.location.state).toEqual({ from: '/dashboard' })
})

test('sends learners without a profile to onboarding', async () => {
  server.use(http.get('/api/auth/me', () => HttpResponse.json({ ...learner, has_profile: false })))

  renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByText('onboarding content')).toBeInTheDocument()
})

test('shows the layout, model and logs out', async () => {
  server.use(http.post('/api/auth/logout', () => new HttpResponse(null, { status: 204 })))
  const { user, router } = renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByText('dashboard content')).toBeInTheDocument()
  expect(screen.getByText('ada')).toBeInTheDocument()
  expect(await screen.findByText('Model: qwen3:4b')).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Log out' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
})

test('offers a retry when the account cannot be loaded', async () => {
  server.use(http.get('/api/auth/me', () => HttpResponse.json({ detail: 'Down', code: 'x' }, { status: 503 })))

  renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByRole('alert')).toHaveTextContent('Down')
  expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
})
```

`src/components/ui/ConfirmDialog.test.tsx`:

```tsx
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { ConfirmDialog } from './ConfirmDialog.tsx'

test('renders content only while open and wires the buttons', async () => {
  const onConfirm = vi.fn()
  const onCancel = vi.fn()
  const { rerender } = render(
    <ConfirmDialog open={false} title="Reset?" confirmLabel="Reset" onConfirm={onConfirm} onCancel={onCancel}>
      This cannot be undone.
    </ConfirmDialog>,
  )
  expect(screen.queryByText('This cannot be undone.')).not.toBeInTheDocument()

  rerender(
    <ConfirmDialog open title="Reset?" confirmLabel="Reset" onConfirm={onConfirm} onCancel={onCancel}>
      This cannot be undone.
    </ConfirmDialog>,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Reset' }))
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))

  expect(onConfirm).toHaveBeenCalledOnce()
  expect(onCancel).toHaveBeenCalledOnce()
})
```

`src/lib/format.test.ts`:

```ts
import { expect, test } from 'vitest'
import { formatDate, formatPercent } from './format.ts'

test('formats percentages and dates', () => {
  expect(formatPercent(0.666)).toBe('67%')
  expect(formatDate('2026-11-07T12:00:00+00:00')).toBe('Nov 7, 2026')
})
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pnpm --filter @study-tutor/web test`
Expected: FAIL. Modules under `src/app`, `src/components/ui` and `src/lib` cannot be resolved.

- [ ] **Step 3: Implement**

`src/components/ui/Button.tsx`:

```tsx
import type { ButtonHTMLAttributes } from 'react'

type Variant = 'primary' | 'secondary' | 'danger'

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-indigo-600 text-white hover:bg-indigo-700 disabled:bg-indigo-300',
  secondary: 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-50 disabled:text-slate-400',
  danger: 'bg-red-600 text-white hover:bg-red-700 disabled:bg-red-300',
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  loading?: boolean
}

export function Button({
  variant = 'primary',
  loading = false,
  disabled,
  className = '',
  type = 'button',
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`inline-flex items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-not-allowed ${VARIANTS[variant]} ${className}`}
      {...rest}
    >
      {children}
    </button>
  )
}
```

`src/components/ui/TextField.tsx`:

```tsx
import { useId, type InputHTMLAttributes } from 'react'

interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  error?: string | null
  hint?: string
}

export function TextField({ label, error, hint, id, className = '', ...rest }: TextFieldProps) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  const hintId = hint ? `${inputId}-hint` : undefined
  const errorId = error ? `${inputId}-error` : undefined
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={inputId} className="text-sm font-medium text-slate-800">
        {label}
      </label>
      <input
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={[hintId, errorId].filter(Boolean).join(' ') || undefined}
        className={`rounded-md border px-3 py-2 text-slate-900 focus-visible:outline-2 focus-visible:outline-indigo-600 ${error ? 'border-red-500' : 'border-slate-300'} ${className}`}
        {...rest}
      />
      {hint && <p id={hintId} className="text-xs text-slate-500">{hint}</p>}
      {error && <p id={errorId} role="alert" className="text-sm text-red-700">{error}</p>}
    </div>
  )
}
```

`src/components/ui/TextArea.tsx`:

```tsx
import { useId, type TextareaHTMLAttributes } from 'react'

interface TextAreaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string
  error?: string | null
  hint?: string
}

export function TextArea({ label, error, hint, id, className = '', ...rest }: TextAreaProps) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  const hintId = hint ? `${inputId}-hint` : undefined
  const errorId = error ? `${inputId}-error` : undefined
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={inputId} className="text-sm font-medium text-slate-800">
        {label}
      </label>
      <textarea
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={[hintId, errorId].filter(Boolean).join(' ') || undefined}
        className={`rounded-md border px-3 py-2 text-slate-900 focus-visible:outline-2 focus-visible:outline-indigo-600 ${error ? 'border-red-500' : 'border-slate-300'} ${className}`}
        {...rest}
      />
      {hint && <p id={hintId} className="text-xs text-slate-500">{hint}</p>}
      {error && <p id={errorId} role="alert" className="text-sm text-red-700">{error}</p>}
    </div>
  )
}
```

`src/components/ui/Alert.tsx`:

```tsx
import type { ReactNode } from 'react'

type Tone = 'error' | 'info' | 'success'

const TONES: Record<Tone, string> = {
  error: 'border-red-200 bg-red-50 text-red-800',
  info: 'border-sky-200 bg-sky-50 text-sky-900',
  success: 'border-emerald-200 bg-emerald-50 text-emerald-900',
}

interface AlertProps {
  tone?: Tone
  title?: string
  children?: ReactNode
  action?: ReactNode
}

export function Alert({ tone = 'info', title, children, action }: AlertProps) {
  return (
    <div role={tone === 'error' ? 'alert' : 'status'} className={`flex flex-col gap-2 rounded-md border p-4 text-sm ${TONES[tone]}`}>
      {title && <p className="font-semibold">{title}</p>}
      {children && <div>{children}</div>}
      {action && <div>{action}</div>}
    </div>
  )
}
```

`src/components/ui/ConfirmDialog.tsx`:

```tsx
import { useEffect, useId, useRef, type ReactNode } from 'react'
import { Button } from './Button.tsx'

interface ConfirmDialogProps {
  open: boolean
  title: string
  children: ReactNode
  confirmLabel: string
  pending?: boolean
  confirmDisabled?: boolean
  onConfirm: () => void
  onCancel: () => void
}

export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  pending = false,
  confirmDisabled = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
  }, [open])

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        onCancel()
      }}
      className="m-auto w-full max-w-md rounded-lg p-6 shadow-xl backdrop:bg-slate-900/50"
    >
      {open && (
        <>
          <h2 id={titleId} className="text-lg font-semibold text-slate-900">{title}</h2>
          <div className="mt-2 flex flex-col gap-3 text-sm text-slate-700">{children}</div>
          <div className="mt-6 flex justify-end gap-3">
            <Button variant="secondary" onClick={onCancel} disabled={pending}>Cancel</Button>
            <Button variant="danger" onClick={onConfirm} loading={pending} disabled={confirmDisabled}>
              {confirmLabel}
            </Button>
          </div>
        </>
      )}
    </dialog>
  )
}
```

`src/lib/format.ts`:

```ts
const DATE_FORMAT = new Intl.DateTimeFormat('en', { dateStyle: 'medium' })

export function formatDate(iso: string): string {
  return DATE_FORMAT.format(new Date(iso))
}

export function formatPercent(score: number): string {
  return `${Math.round(score * 100)}%`
}
```

`src/lib/labels.ts`:

```ts
import type { FinishReason, TopicReason } from '../api/types.ts'

export const REASON_LABELS: Record<TopicReason, string> = {
  new: 'New topic',
  review_due: 'Review due',
  reinforce: 'Needs another pass',
}

export const FINISH_MESSAGES: Record<FinishReason, string> = {
  learner_finished: 'Nice work. Your progress is saved, so pick up where you left off any time.',
  all_caught_up: "You've covered everything that's due. Reviews will show up on your dashboard.",
  session_limit: "That's a full session. Take a break and come back for the next topic.",
}
```

`src/app/queryKeys.ts`:

```ts
export const queryKeys = {
  me: ['me'] as const,
  health: ['health'] as const,
  profile: ['profile'] as const,
  progress: ['progress'] as const,
  session: (sessionId: string) => ['session', sessionId] as const,
}
```

`src/app/queryClient.ts`:

```ts
import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'
import { ApiError, isUnauthorized } from '../api/http.ts'
import { queryKeys } from './queryKeys.ts'

export function createQueryClient({ retry = true }: { retry?: boolean } = {}): QueryClient {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onError: (error, query) => {
        if (isUnauthorized(error) && query.queryKey[0] !== queryKeys.me[0]) client.setQueryData(queryKeys.me, null)
      },
    }),
    mutationCache: new MutationCache({
      onError: (error) => {
        if (isUnauthorized(error)) client.setQueryData(queryKeys.me, null)
      },
    }),
    defaultOptions: {
      queries: {
        refetchOnWindowFocus: false,
        retry: (failureCount, error) =>
          retry && !(error instanceof ApiError && error.status > 0 && error.status < 500) && failureCount < 2,
      },
      mutations: { retry: false },
    },
  })
  return client
}
```

`src/app/useMe.ts`:

```ts
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client.ts'
import { isUnauthorized } from '../api/http.ts'
import type { LearnerOut } from '../api/types.ts'
import { queryKeys } from './queryKeys.ts'

async function fetchMe(): Promise<LearnerOut | null> {
  try {
    return await api.me()
  } catch (error) {
    if (isUnauthorized(error)) return null
    throw error
  }
}

export function useMe() {
  return useQuery({ queryKey: queryKeys.me, queryFn: fetchMe, staleTime: 60_000 })
}
```

`src/app/RequireAuth.tsx`:

```tsx
import { Navigate, Outlet, useLocation } from 'react-router'
import { Alert } from '../components/ui/Alert.tsx'
import { Button } from '../components/ui/Button.tsx'
import { useMe } from './useMe.ts'

export function RequireAuth() {
  const me = useMe()
  const location = useLocation()

  if (me.isPending) return <p className="p-8 text-slate-600">Loading…</p>
  if (me.isError) {
    return (
      <div className="mx-auto max-w-md p-8">
        <Alert
          tone="error"
          title="Could not load your account"
          action={<Button variant="secondary" onClick={() => void me.refetch()}>Try again</Button>}
        >
          {me.error.message}
        </Alert>
      </div>
    )
  }
  if (!me.data) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (!me.data.has_profile && location.pathname !== '/onboarding') return <Navigate to="/onboarding" replace />
  return <Outlet />
}
```

`src/app/Layout.tsx`:

```tsx
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, NavLink, Outlet, useNavigate } from 'react-router'
import { api } from '../api/client.ts'
import { Button } from '../components/ui/Button.tsx'
import { queryKeys } from './queryKeys.ts'
import { useMe } from './useMe.ts'

const navClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-md px-3 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-indigo-600 ${isActive ? 'bg-indigo-50 text-indigo-700' : 'text-slate-600 hover:text-slate-900'}`

export function Layout() {
  const me = useMe()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const health = useQuery({ queryKey: queryKeys.health, queryFn: api.health, staleTime: Infinity })
  const logout = useMutation({
    mutationFn: api.logout,
    onSettled: () => {
      queryClient.clear()
      queryClient.setQueryData(queryKeys.me, null)
      void navigate('/login', { replace: true })
    },
  })

  return (
    <div className="flex min-h-svh flex-col bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-3xl flex-wrap items-center gap-4 px-4 py-3">
          <Link to="/dashboard" className="text-lg font-semibold text-slate-900">Study Tutor</Link>
          <nav aria-label="Main" className="flex gap-1">
            <NavLink to="/dashboard" className={navClass}>Dashboard</NavLink>
            <NavLink to="/settings" className={navClass}>Settings</NavLink>
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <span className="text-sm text-slate-600">{me.data?.username}</span>
            <Button variant="secondary" onClick={() => logout.mutate()} loading={logout.isPending}>Log out</Button>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8">
        <Outlet />
      </main>
      <footer className="py-4 text-center text-xs text-slate-500">
        {health.data ? `Model: ${health.data.model}` : null}
      </footer>
    </div>
  )
}
```

`src/app/NotFoundPage.tsx`:

```tsx
import { Link } from 'react-router'

export function NotFoundPage() {
  return (
    <main className="mx-auto flex min-h-svh max-w-md flex-col justify-center gap-4 px-4">
      <h1 className="text-2xl font-semibold text-slate-900">Page not found</h1>
      <Link to="/dashboard" className="text-indigo-700 underline">Go to your dashboard</Link>
    </main>
  )
}
```

`src/app/routes.tsx` (later tasks add pages to the marked places):

```tsx
import { Navigate, type RouteObject } from 'react-router'
import { Layout } from './Layout.tsx'
import { NotFoundPage } from './NotFoundPage.tsx'
import { RequireAuth } from './RequireAuth.tsx'

export const routes: RouteObject[] = [
  // Public pages (Task 20 adds /login and /register here).
  {
    element: <RequireAuth />,
    children: [
      {
        element: <Layout />,
        children: [
          { index: true, element: <Navigate to="/dashboard" replace /> },
          // Protected pages (Tasks 21, 22, 23, 25, 29 add theirs here).
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]
```

Replace `src/main.tsx`:

```tsx
import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router'
import { createQueryClient } from './app/queryClient.ts'
import { routes } from './app/routes.tsx'
import './index.css'

const queryClient = createQueryClient()
const router = createBrowserRouter(routes)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
)
```

Replace `src/index.css` (Tailwind has no typography plugin installed, so lesson Markdown gets a few base styles):

```css
@import 'tailwindcss';

body {
  @apply bg-slate-50 text-slate-900 antialiased;
}

.lesson h1, .lesson h2, .lesson h3 {
  @apply mt-4 font-semibold text-slate-900;
}
.lesson p { @apply my-2 leading-relaxed; }
.lesson ul { @apply my-2 list-disc pl-6; }
.lesson ol { @apply my-2 list-decimal pl-6; }
.lesson code { @apply rounded bg-slate-100 px-1 py-0.5 font-mono text-sm; }
.lesson pre { @apply my-3 overflow-x-auto rounded-md bg-slate-900 p-4 text-slate-100; }
.lesson pre code { @apply bg-transparent p-0 text-inherit; }
```

Delete `src/App.tsx` and `src/App.test.tsx`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pnpm --filter @study-tutor/web test && pnpm --filter @study-tutor/web typecheck && pnpm --filter @study-tutor/web lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web
git commit -m "feat(web): UI kit, auth guard, app shell and routing"
```

---

### Task 20: Login and registration pages

**Files:**
- Create: `src/features/auth/validation.ts`, `src/features/auth/AuthForm.tsx`, `src/features/auth/LoginPage.tsx`, `src/features/auth/RegisterPage.tsx`
- Modify: `src/app/routes.tsx`
- Test: `src/features/auth/validation.test.ts`, `src/features/auth/AuthForm.test.tsx`

**Interfaces:**
- Consumes: `api.login`, `api.register`, `queryKeys.me`, UI kit.
- Produces: `validateCredentials(username, password, mode: 'login' | 'register'): CredentialErrors`, `LoginPage`, `RegisterPage`, routes `/login` and `/register`. On success the page caches `me` and navigates to `state.from`, `/dashboard` or `/onboarding` (when there is no profile).

- [ ] **Step 1: Write the failing tests**

`src/features/auth/validation.test.ts`:

```ts
import { expect, test } from 'vitest'
import { validateCredentials } from './validation.ts'

test('registration rules mirror the API', () => {
  expect(validateCredentials('ada', 'correct horse', 'register')).toEqual({})
  expect(validateCredentials('a', 'correct horse', 'register').username).toMatch(/3 to 32/)
  expect(validateCredentials('has space', 'correct horse', 'register').username).toBeDefined()
  expect(validateCredentials('ada', 'short', 'register').password).toMatch(/at least 8/)
  expect(validateCredentials('ada', 'é'.repeat(37), 'register').password).toMatch(/72 bytes/)
})

test('login only requires something in each field', () => {
  expect(validateCredentials('ada', 'x', 'login')).toEqual({})
  expect(validateCredentials('', '', 'login')).toEqual({
    username: 'Enter your username.', password: 'Enter your password.',
  })
})
```

`src/features/auth/AuthForm.test.tsx`:

```tsx
import { screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { learner } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'

const anonymous = http.get('/api/auth/me', () =>
  HttpResponse.json({ detail: 'Please log in to continue.', code: 'unauthorized' }, { status: 401 }))

test('registering sends new learners to onboarding', async () => {
  server.use(anonymous, http.post('/api/auth/register', async ({ request }) => {
    expect(await request.json()).toEqual({ username: 'ada', password: 'correct horse' })
    return HttpResponse.json({ ...learner, has_profile: false }, { status: 201 })
  }))
  const { user, router } = renderApp('/register')

  await user.type(await screen.findByLabelText('Username'), 'ada')
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Create account' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/onboarding'))
})

test('shows validation errors without calling the API', async () => {
  server.use(anonymous)
  const { user } = renderApp('/register')

  await user.click(await screen.findByRole('button', { name: 'Create account' }))

  expect(screen.getAllByRole('alert').map((a) => a.textContent)).toEqual([
    'Use 3 to 32 letters, numbers, dots, dashes or underscores.',
    'Use at least 8 characters.',
  ])
})

test('shows the API message when login fails', async () => {
  server.use(anonymous, http.post('/api/auth/login', () =>
    HttpResponse.json({ detail: 'Incorrect username or password.', code: 'unauthorized' }, { status: 401 })))
  const { user } = renderApp('/login')

  await user.type(await screen.findByLabelText('Username'), 'ada')
  await user.type(screen.getByLabelText('Password'), 'wrong horse')
  await user.click(screen.getByRole('button', { name: 'Log in' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect username or password.')
})

```

(The "return to the requested page after login" test lives in Task 25, because it needs a protected route that exists, `/settings`.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `pnpm --filter @study-tutor/web test -- src/features/auth`
Expected: FAIL. `./validation.ts` cannot be resolved, and `/register` renders the not-found page.

- [ ] **Step 3: Implement**

`src/features/auth/validation.ts`:

```ts
export interface CredentialErrors {
  username?: string
  password?: string
}

const USERNAME = /^[A-Za-z0-9_.-]{3,32}$/

export function validateCredentials(
  username: string,
  password: string,
  mode: 'login' | 'register',
): CredentialErrors {
  const errors: CredentialErrors = {}
  if (mode === 'login') {
    if (!username.trim()) errors.username = 'Enter your username.'
    if (!password) errors.password = 'Enter your password.'
    return errors
  }
  if (!USERNAME.test(username.trim())) errors.username = 'Use 3 to 32 letters, numbers, dots, dashes or underscores.'
  if (password.length < 8) errors.password = 'Use at least 8 characters.'
  else if (new TextEncoder().encode(password).length > 72) errors.password = 'Use at most 72 bytes (about 72 letters).'
  return errors
}
```

`src/features/auth/AuthForm.tsx`:

```tsx
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { TextField } from '../../components/ui/TextField.tsx'
import { validateCredentials, type CredentialErrors } from './validation.ts'

interface AuthFormProps {
  mode: 'login' | 'register'
}

export function AuthForm({ mode }: AuthFormProps) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<CredentialErrors>({})
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from

  const submit = useMutation({
    mutationFn: () =>
      mode === 'login' ? api.login(username.trim(), password) : api.register(username.trim(), password),
    onSuccess: (learner) => {
      queryClient.setQueryData(queryKeys.me, learner)
      void navigate(learner.has_profile ? (from ?? '/dashboard') : '/onboarding', { replace: true })
    },
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const found = validateCredentials(username, password, mode)
    setErrors(found)
    if (Object.keys(found).length === 0) submit.mutate()
  }

  const isLogin = mode === 'login'
  return (
    <main className="mx-auto flex min-h-svh max-w-sm flex-col justify-center gap-6 px-4">
      <h1 className="text-2xl font-semibold text-slate-900">{isLogin ? 'Log in' : 'Create your account'}</h1>
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <TextField
          label="Username"
          name="username"
          autoComplete="username"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          error={errors.username}
        />
        <TextField
          label="Password"
          name="password"
          type="password"
          autoComplete={isLogin ? 'current-password' : 'new-password'}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password}
          hint={isLogin ? undefined : '8 to 72 characters.'}
        />
        {submit.isError && <Alert tone="error">{submit.error.message}</Alert>}
        <Button type="submit" loading={submit.isPending}>{isLogin ? 'Log in' : 'Create account'}</Button>
      </form>
      <p className="text-sm text-slate-600">
        {isLogin ? 'New here? ' : 'Already have an account? '}
        <Link to={isLogin ? '/register' : '/login'} state={location.state} className="text-indigo-700 underline">
          {isLogin ? 'Create an account' : 'Log in'}
        </Link>
      </p>
    </main>
  )
}
```

`src/features/auth/LoginPage.tsx`:

```tsx
import { AuthForm } from './AuthForm.tsx'

export function LoginPage() {
  return <AuthForm mode="login" />
}
```

`src/features/auth/RegisterPage.tsx`:

```tsx
import { AuthForm } from './AuthForm.tsx'

export function RegisterPage() {
  return <AuthForm mode="register" />
}
```

In `src/app/routes.tsx`, import both pages and replace the public-pages comment with:

```tsx
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pnpm --filter @study-tutor/web test && pnpm --filter @study-tutor/web typecheck`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web/src
git commit -m "feat(web): login and registration"
```

---

### Task 21: Onboarding (profile and syllabus)

**Files:**
- Create: `src/features/onboarding/OnboardingPage.tsx`
- Modify: `src/app/routes.tsx` (`{ path: '/onboarding', element: <OnboardingPage /> }` under the protected pages)
- Test: `src/features/onboarding/OnboardingPage.test.tsx`

**Interfaces:**
- Consumes: `api.createProfile`, `useMe`, `queryKeys`, UI kit.
- Produces: `OnboardingPage`. Learners with a profile are redirected to `/dashboard`. After success the page shows the drafted syllabus and a "Go to dashboard" button.

- [ ] **Step 1: Write the failing tests**

`src/features/onboarding/OnboardingPage.test.tsx`:

```tsx
import { screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { learner, profile } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'

const noProfile = http.get('/api/auth/me', () => HttpResponse.json({ ...learner, has_profile: false }))

test('drafts and shows a syllabus', async () => {
  server.use(noProfile, http.put('/api/profile', async ({ request }) => {
    expect(await request.json()).toEqual({ subject: 'Python', goals: 'Automate small tasks' })
    return HttpResponse.json(profile)
  }))
  const { user, router } = renderApp('/onboarding')

  await user.type(await screen.findByLabelText('Subject'), 'Python')
  await user.type(screen.getByLabelText('Your goals'), 'Automate small tasks')
  await user.click(screen.getByRole('button', { name: 'Draft my syllabus' }))

  const list = await screen.findByRole('list', { name: 'Syllabus' })
  expect(list).toHaveTextContent('Variables')
  expect(list).toHaveTextContent('Loops')

  // The cached learner was updated to has_profile: true, so RequireAuth lets the dashboard through.
  await user.click(screen.getByRole('button', { name: 'Go to dashboard' }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/dashboard'))
})

test('validates the form', async () => {
  server.use(noProfile)
  const { user } = renderApp('/onboarding')

  await user.type(await screen.findByLabelText('Subject'), 'P')
  await user.click(screen.getByRole('button', { name: 'Draft my syllabus' }))

  expect(screen.getAllByRole('alert').map((a) => a.textContent)).toEqual([
    'Use 2 to 100 characters.',
    'Describe your goals in 5 to 500 characters.',
  ])
})

test('keeps the form and explains model errors', async () => {
  server.use(noProfile, http.put('/api/profile', () => HttpResponse.json(
    { detail: 'The tutor model is unavailable. Check that Ollama is running.', code: 'llm_unavailable' },
    { status: 503 },
  )))
  const { user } = renderApp('/onboarding')

  await user.type(await screen.findByLabelText('Subject'), 'Python')
  await user.type(screen.getByLabelText('Your goals'), 'Automate small tasks')
  await user.click(screen.getByRole('button', { name: 'Draft my syllabus' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('Check that Ollama is running')
  expect(screen.getByLabelText('Subject')).toHaveValue('Python')
})

test('learners with a profile go to the dashboard', async () => {
  const { router } = renderApp('/onboarding')
  await waitFor(() => expect(router.state.location.pathname).toBe('/dashboard'))
})
```

The last test lands on `/dashboard`, which Task 22 builds. Until then that path renders the not-found page, but the pathname assertion still holds. Task 22 adds a `/api/progress` default handler for it.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pnpm --filter @study-tutor/web test -- src/features/onboarding`
Expected: FAIL. The module cannot be resolved.

- [ ] **Step 3: Implement**

`src/features/onboarding/OnboardingPage.tsx`:

```tsx
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import type { LearnerOut } from '../../api/types.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { useMe } from '../../app/useMe.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { TextArea } from '../../components/ui/TextArea.tsx'
import { TextField } from '../../components/ui/TextField.tsx'

interface ProfileErrors {
  subject?: string
  goals?: string
}

function validate(subject: string, goals: string): ProfileErrors {
  const errors: ProfileErrors = {}
  const s = subject.trim()
  const g = goals.trim()
  if (s.length < 2 || s.length > 100) errors.subject = 'Use 2 to 100 characters.'
  if (g.length < 5 || g.length > 500) errors.goals = 'Describe your goals in 5 to 500 characters.'
  return errors
}

export function OnboardingPage() {
  const me = useMe()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [subject, setSubject] = useState('')
  const [goals, setGoals] = useState('')
  const [errors, setErrors] = useState<ProfileErrors>({})
  const create = useMutation({
    mutationFn: () => api.createProfile(subject.trim(), goals.trim()),
    onSuccess: (created) => {
      queryClient.setQueryData(queryKeys.profile, created)
      // Update the cached learner directly; a refetch could race and still report has_profile: false.
      queryClient.setQueryData<LearnerOut | null>(queryKeys.me, (current) =>
        current ? { ...current, has_profile: true } : current,
      )
    },
  })

  if (me.data?.has_profile && !create.data) return <Navigate to="/dashboard" replace />

  if (create.data) {
    return (
      <section className="flex flex-col gap-6">
        <h1 className="text-2xl font-semibold">Your syllabus for {create.data.subject}</h1>
        <ol aria-label="Syllabus" className="flex flex-col gap-3">
          {create.data.topics.map((topic) => (
            <li key={topic.id} className="rounded-md border border-slate-200 bg-white p-4">
              <p className="font-medium">{topic.position + 1}. {topic.title}</p>
              <p className="text-sm text-slate-600">{topic.summary}</p>
            </li>
          ))}
        </ol>
        <Button onClick={() => void navigate('/dashboard')}>Go to dashboard</Button>
      </section>
    )
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const found = validate(subject, goals)
    setErrors(found)
    if (Object.keys(found).length === 0) create.mutate()
  }

  return (
    <section className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">What do you want to learn?</h1>
        <p className="mt-1 text-slate-600">The tutor drafts a short syllabus from your subject and goals.</p>
      </div>
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <TextField
          label="Subject"
          value={subject}
          onChange={(event) => setSubject(event.target.value)}
          error={errors.subject}
          hint="For example: Python, organic chemistry, music theory."
          disabled={create.isPending}
        />
        <TextArea
          label="Your goals"
          rows={4}
          value={goals}
          onChange={(event) => setGoals(event.target.value)}
          error={errors.goals}
          hint="What should you be able to do when you're done?"
          disabled={create.isPending}
        />
        {create.isPending && (
          <p role="status" className="text-sm text-slate-600">
            Drafting your syllabus. This can take up to a minute with a local model.
          </p>
        )}
        {create.isError && <Alert tone="error">{create.error.message}</Alert>}
        <Button type="submit" loading={create.isPending}>Draft my syllabus</Button>
      </form>
    </section>
  )
}
```

Add `{ path: '/onboarding', element: <OnboardingPage /> }` to the protected pages in `routes.tsx`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pnpm --filter @study-tutor/web test && pnpm --filter @study-tutor/web typecheck`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web/src
git commit -m "feat(web): onboarding with drafted syllabus"
```

---

### Task 22: Dashboard (progress, recommendation, start)

**Files:**
- Create: `src/features/dashboard/DashboardPage.tsx`, `src/features/dashboard/TopicList.tsx`
- Modify: `src/app/routes.tsx` (`/dashboard`), `src/test/handlers.ts` (default `/api/progress` handler)
- Test: `src/features/dashboard/DashboardPage.test.tsx`

**Interfaces:**
- Consumes: `api.getProgress`, `api.startSession`, `REASON_LABELS`, `formatDate`, `formatPercent`.
- Produces: `DashboardPage`, `TopicList({ topics: TopicProgressOut[] })`. "Study now" navigates to `/study/:sessionId`.

- [ ] **Step 1: Write the failing tests**

Add to `defaultHandlers` in `src/test/handlers.ts` (import `progress` from fixtures):

```ts
  http.get('/api/progress', () => HttpResponse.json(progress)),
```

`src/features/dashboard/DashboardPage.test.tsx`:

```tsx
import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { progress, sessionView } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'

test('shows progress, recommendation and topic states', async () => {
  renderApp('/dashboard')

  expect(await screen.findByRole('heading', { name: 'Python' })).toBeInTheDocument()
  expect(screen.getByRole('progressbar', { name: 'Topics mastered' })).toHaveAttribute('aria-valuenow', '1')
  expect(screen.getByText('1 of 3 topics mastered')).toBeInTheDocument()
  expect(screen.getByTestId('recommendation')).toHaveTextContent('Conditionals')
  expect(screen.getByTestId('recommendation')).toHaveTextContent('New topic')

  const loops = screen.getByRole('listitem', { name: 'Loops' })
  expect(within(loops).getByText('Review due')).toBeInTheDocument()
  expect(within(loops).getByText('Last score 33%')).toBeInTheDocument()
  expect(within(loops).getByText('Thinks range(3) includes 3')).toBeInTheDocument()
  expect(within(screen.getByRole('listitem', { name: 'Variables' })).getByText('Mastered')).toBeInTheDocument()
  expect(within(screen.getByRole('listitem', { name: 'Conditionals' })).getByText('Not started')).toBeInTheDocument()
})

test('starts a session', async () => {
  server.use(
    http.post('/api/sessions', () => HttpResponse.json({ session_id: 'S9', resumed: false })),
    http.get('/api/sessions/S9', () => HttpResponse.json(sessionView({ session_id: 'S9', needs_start: false }))),
  )
  const { user, router } = renderApp('/dashboard')

  await user.click(await screen.findByRole('button', { name: 'Study now' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/study/S9'))
})

test('celebrates when everything is caught up', async () => {
  server.use(http.get('/api/progress', () => HttpResponse.json({ ...progress, recommendation: null })))
  renderApp('/dashboard')

  expect(await screen.findByText(/You're all caught up/)).toBeInTheDocument()
})

test('offers a retry when progress fails to load', async () => {
  server.use(http.get('/api/progress', () =>
    HttpResponse.json({ detail: 'Database unavailable', code: 'internal_error' }, { status: 500 })))
  renderApp('/dashboard')

  expect(await screen.findByRole('alert')).toHaveTextContent('Database unavailable')
  expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
})
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pnpm --filter @study-tutor/web test -- src/features/dashboard`
Expected: FAIL. The module cannot be resolved.

- [ ] **Step 3: Implement**

`src/features/dashboard/TopicList.tsx`:

```tsx
import type { TopicProgressOut } from '../../api/types.ts'
import { formatDate, formatPercent } from '../../lib/format.ts'

function statusOf(topic: TopicProgressOut): { label: string; className: string } {
  if (topic.review_due) return { label: 'Review due', className: 'bg-amber-100 text-amber-900' }
  if (topic.mastered) return { label: 'Mastered', className: 'bg-emerald-100 text-emerald-900' }
  if (topic.attempts === 0) return { label: 'Not started', className: 'bg-slate-100 text-slate-700' }
  return { label: 'In progress', className: 'bg-sky-100 text-sky-900' }
}

export function TopicList({ topics }: { topics: TopicProgressOut[] }) {
  return (
    <section aria-labelledby="topics-heading" className="flex flex-col gap-3">
      <h2 id="topics-heading" className="text-lg font-semibold">Topics</h2>
      <ul className="flex flex-col gap-3">
        {topics.map((topic) => {
          const status = statusOf(topic)
          const titleId = `topic-${topic.topic_id}`
          return (
            <li key={topic.topic_id} aria-labelledby={titleId} className="rounded-md border border-slate-200 bg-white p-4">
              <div className="flex flex-wrap items-center gap-2">
                <p id={titleId} className="font-medium">{topic.title}</p>
                <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${status.className}`}>{status.label}</span>
              </div>
              <p className="text-sm text-slate-600">{topic.summary}</p>
              <div className="mt-2 flex flex-wrap gap-4 text-xs text-slate-500">
                {topic.last_score !== null && <span>Last score {formatPercent(topic.last_score)}</span>}
                {topic.due_at && <span>Next review {formatDate(topic.due_at)}</span>}
              </div>
              {topic.misconceptions.length > 0 && (
                <details className="mt-2 text-sm">
                  <summary className="cursor-pointer text-slate-700">Things to watch ({topic.misconceptions.length})</summary>
                  <ul className="mt-1 list-disc pl-5 text-slate-600">
                    {topic.misconceptions.map((item) => <li key={item}>{item}</li>)}
                  </ul>
                </details>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
```

`src/features/dashboard/DashboardPage.tsx`:

```tsx
import { useMutation, useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { REASON_LABELS } from '../../lib/labels.ts'
import { TopicList } from './TopicList.tsx'

export function DashboardPage() {
  const navigate = useNavigate()
  const progress = useQuery({ queryKey: queryKeys.progress, queryFn: api.getProgress })
  const start = useMutation({
    mutationFn: api.startSession,
    onSuccess: (session) => void navigate(`/study/${session.session_id}`),
  })

  if (progress.isPending) return <p className="text-slate-600">Loading your progress…</p>
  if (progress.isError) {
    return (
      <Alert
        tone="error"
        title="Could not load your progress"
        action={<Button variant="secondary" onClick={() => void progress.refetch()}>Try again</Button>}
      >
        {progress.error.message}
      </Alert>
    )
  }

  const data = progress.data
  const percent = data.total_topics ? Math.round((data.mastered_count / data.total_topics) * 100) : 0
  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-3">
        <h1 className="text-2xl font-semibold">{data.subject}</h1>
        <div
          role="progressbar"
          aria-label="Topics mastered"
          aria-valuemin={0}
          aria-valuemax={data.total_topics}
          aria-valuenow={data.mastered_count}
          className="h-2 w-full overflow-hidden rounded-full bg-slate-200"
        >
          <div className="h-full bg-indigo-600" style={{ width: `${percent}%` }} />
        </div>
        <p className="text-sm text-slate-600">{data.mastered_count} of {data.total_topics} topics mastered</p>
      </section>

      <section data-testid="recommendation" className="flex flex-col gap-3 rounded-lg border border-indigo-200 bg-white p-5">
        <h2 className="text-lg font-semibold">Next up</h2>
        {data.recommendation ? (
          <p>
            <span className="font-medium">{data.recommendation.title}</span>{' '}
            <span className="text-sm text-slate-600">· {REASON_LABELS[data.recommendation.reason]}</span>
          </p>
        ) : (
          <p className="text-slate-700">You're all caught up. Reviews will appear here when they're due.</p>
        )}
        {start.isError && <Alert tone="error">{start.error.message}</Alert>}
        <div>
          <Button onClick={() => start.mutate()} loading={start.isPending}>Study now</Button>
        </div>
      </section>

      <TopicList topics={data.topics} />
    </div>
  )
}
```

Add `{ path: '/dashboard', element: <DashboardPage /> }` to the protected pages in `routes.tsx`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pnpm --filter @study-tutor/web test && pnpm --filter @study-tutor/web typecheck && pnpm --filter @study-tutor/web lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web/src
git commit -m "feat(web): progress dashboard with recommendation"
```

---

### Task 23: Study session — streaming lesson, multiple choice, errors, resume

**Files:**
- Create: `src/features/study/studyReducer.ts`, `src/features/study/useStudySession.ts`, `src/features/study/StudyPage.tsx`, `src/features/study/LessonView.tsx`, `src/features/study/QuestionCard.tsx`, `src/features/study/FeedbackPanel.tsx`
- Modify: `src/app/routes.tsx` (`/study/:sessionId`)
- Test: `src/features/study/studyReducer.test.ts`, `src/features/study/StudyPage.test.tsx`

**Interfaces:**
- Consumes: `advanceSession` (Task 18), `api.getSession`, types, `formatPercent`, UI kit.
- Produces:
  - `studyReducer(state: StudyState, action: StudyAction): StudyState`, `initialStudyState`, `StudyState { phase: 'loading'|'ready'|'working'|'finished'; topic; sources; lesson; feedback; prompt; completed: TopicCompleteEvent | null; finishedReason: FinishReason | null; error: UiError | null }`.
  - `useStudySession(sessionId)` → `{ state, snapshotError, snapshotPending, send(command), retry() }`. It starts automatically once when the snapshot says `needs_start`. An in-flight request is never aborted on unmount, which keeps React StrictMode's double effects from causing a 409.
  - `StudyPage`; `LessonView({ lesson, streaming, sources })`; `QuestionCard({ prompt, disabled, onSubmit })`, which handles both MCQ and short answers (the short-answer UI is tested in Task 24); `FeedbackPanel({ feedback })`.

- [ ] **Step 1: Write the failing tests**

`src/features/study/studyReducer.test.ts`:

```ts
import { expect, test } from 'vitest'
import { correctFeedback, mcqEvent, sessionView, topic } from '../../test/fixtures.ts'
import { initialStudyState, studyReducer } from './studyReducer.ts'

test('applies a streamed topic', () => {
  let state = studyReducer(initialStudyState, { type: 'request' })
  state = studyReducer(state, { type: 'event', event: { event: 'topic_started', topic, sources: [] } })
  state = studyReducer(state, { type: 'event', event: { event: 'lesson_delta', text: 'A ' } })
  state = studyReducer(state, { type: 'event', event: { event: 'lesson_delta', text: 'variable' } })
  state = studyReducer(state, { type: 'event', event: mcqEvent })
  state = studyReducer(state, { type: 'settled' })

  expect(state).toMatchObject({ phase: 'ready', lesson: 'A variable', prompt: mcqEvent, topic })
})

test('feedback clears the prompt and a new topic resets the lesson', () => {
  let state = studyReducer(initialStudyState, { type: 'snapshot', view: sessionView({ lesson: 'old', prompt: mcqEvent, needs_start: false }) })
  state = studyReducer(state, { type: 'event', event: { event: 'feedback', feedback: correctFeedback } })
  expect(state.prompt).toBeNull()
  expect(state.feedback).toEqual([correctFeedback])

  state = studyReducer(state, { type: 'event', event: { event: 'topic_started', topic, sources: [] } })
  expect(state).toMatchObject({ lesson: '', feedback: [], prompt: null })
})

test('errors and finishing', () => {
  let state = studyReducer(initialStudyState, { type: 'request' })
  state = studyReducer(state, { type: 'event', event: { event: 'error', code: 'llm_unavailable', detail: 'Down' } })
  state = studyReducer(state, { type: 'settled' })
  expect(state).toMatchObject({ phase: 'ready', error: { code: 'llm_unavailable', message: 'Down' } })

  state = studyReducer(state, { type: 'event', event: { event: 'session_finished', reason: 'learner_finished' } })
  state = studyReducer(state, { type: 'settled' })
  expect(state).toMatchObject({ phase: 'finished', finishedReason: 'learner_finished' })
})
```

`src/features/study/StudyPage.test.tsx`:

```tsx
import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { correctFeedback, mcqEvent, sessionView, topic } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'
import { sseResponse } from '../../test/sse.ts'

const lessonEvents = [
  { event: 'topic_started' as const, topic, sources: [] },
  { event: 'lesson_delta' as const, text: 'A **variable** names ' },
  { event: 'lesson_delta' as const, text: 'a value.' },
  mcqEvent,
]

test('streams the lesson and shows the first question', async () => {
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView())),
    http.post('/api/sessions/S1/advance', () => sseResponse(lessonEvents)),
  )
  renderApp('/study/S1')

  expect(await screen.findByText('What does count = 3 do?')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Variables' })).toBeInTheDocument()
  expect(screen.getByText('variable').tagName).toBe('STRONG')
  expect(screen.getByText('Question 1 of 3')).toBeInTheDocument()
})

test('answering shows feedback and the next question', async () => {
  const nextQuestion = { ...mcqEvent, index: 1, question: { ...mcqEvent.question, prompt: 'Second question?' } }
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
      topic, lesson: 'A variable names a value.', prompt: mcqEvent, needs_start: false,
    }))),
    http.post('/api/sessions/S1/advance', async ({ request }) => {
      expect(await request.json()).toEqual({ kind: 'answer', answer: { kind: 'mcq', selected_index: 0 } })
      return sseResponse([{ event: 'feedback', feedback: correctFeedback }, nextQuestion])
    }),
  )
  const { user } = renderApp('/study/S1')

  const submit = await screen.findByRole('button', { name: 'Check answer' })
  expect(submit).toBeDisabled()
  await user.click(screen.getByRole('radio', { name: 'Stores 3' }))
  await user.click(submit)

  expect(await screen.findByText('Second question?')).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Feedback for question 1' })).toHaveTextContent('Correct · 100%')
})

test('restores a session from the snapshot', async () => {
  server.use(http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
    topic, lesson: 'Restored lesson text.', feedback: [correctFeedback],
    prompt: { ...mcqEvent, index: 1 }, needs_start: false,
  }))))
  renderApp('/study/S1')

  expect(await screen.findByText('Restored lesson text.')).toBeInTheDocument()
  expect(screen.getByText('Question 2 of 3')).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Feedback for question 1' })).toBeInTheDocument()
})

test('shows a model error with a retry button', async () => {
  let calls = 0
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView())),
    http.post('/api/sessions/S1/advance', () => {
      calls += 1
      return calls === 1
        ? sseResponse([{ event: 'error', code: 'llm_unavailable', detail: 'Check that Ollama is running.' }])
        : sseResponse(lessonEvents)
    }),
  )
  const { user } = renderApp('/study/S1')

  expect(await screen.findByRole('alert')).toHaveTextContent('Check that Ollama is running.')
  await user.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByText('What does count = 3 do?')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('shows conflicts returned before the stream starts', async () => {
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView())),
    http.post('/api/sessions/S1/advance', () => HttpResponse.json(
      { detail: 'This session is already working on a request. Wait for it to finish.', code: 'conflict' },
      { status: 409 },
    )),
  )
  renderApp('/study/S1')

  expect(await screen.findByRole('alert')).toHaveTextContent('already working')
})

test('unknown sessions link back to the dashboard', async () => {
  server.use(http.get('/api/sessions/S404', () =>
    HttpResponse.json({ detail: 'Study session not found.', code: 'not_found' }, { status: 404 })))
  renderApp('/study/S404')

  expect(await screen.findByRole('alert')).toHaveTextContent('Study session not found.')
  expect(screen.getByRole('link', { name: 'Back to dashboard' })).toBeInTheDocument()
})
```

In `shows a model error with a retry button`, "Try again" calls `retry()`. That re-fetches the snapshot (still `needs_start`, served by the same GET handler) and sends `start` again, which hits the second branch of the handler.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pnpm --filter @study-tutor/web test -- src/features/study`
Expected: FAIL. The modules cannot be resolved.

- [ ] **Step 3: Implement**

`src/features/study/studyReducer.ts`:

```ts
import type {
  AnswerFeedback,
  FinishReason,
  PromptEvent,
  SessionView,
  SourceRef,
  TopicCompleteEvent,
  TopicPublic,
  TutorEvent,
} from '../../api/types.ts'

export interface UiError {
  code: string
  message: string
}

export interface StudyState {
  phase: 'loading' | 'ready' | 'working' | 'finished'
  topic: TopicPublic | null
  sources: SourceRef[]
  lesson: string
  feedback: AnswerFeedback[]
  prompt: PromptEvent | null
  completed: TopicCompleteEvent | null
  finishedReason: FinishReason | null
  error: UiError | null
}

export type StudyAction =
  | { type: 'snapshot'; view: SessionView }
  | { type: 'event'; event: TutorEvent }
  | { type: 'request' }
  | { type: 'settled' }
  | { type: 'failed'; error: UiError }

export const initialStudyState: StudyState = {
  phase: 'loading',
  topic: null,
  sources: [],
  lesson: '',
  feedback: [],
  prompt: null,
  completed: null,
  finishedReason: null,
  error: null,
}

function applyEvent(state: StudyState, event: TutorEvent): StudyState {
  switch (event.event) {
    case 'topic_started':
      return { ...state, topic: event.topic, sources: event.sources, lesson: '', feedback: [], prompt: null, completed: null }
    case 'lesson_delta':
      return { ...state, lesson: state.lesson + event.text }
    case 'question':
      return { ...state, prompt: event }
    case 'feedback':
      return { ...state, feedback: [...state.feedback, event.feedback], prompt: null }
    case 'topic_complete':
      return { ...state, completed: event }
    case 'decision':
      return { ...state, prompt: event }
    case 'session_finished':
      return { ...state, phase: 'finished', prompt: null, finishedReason: event.reason }
    case 'error':
      return { ...state, error: { code: event.code, message: event.detail } }
  }
}

export function studyReducer(state: StudyState, action: StudyAction): StudyState {
  switch (action.type) {
    case 'snapshot': {
      const view = action.view
      return {
        ...state,
        phase: view.status === 'finished' ? 'finished' : 'ready',
        topic: view.topic,
        sources: view.sources,
        lesson: view.lesson,
        feedback: view.feedback,
        prompt: view.prompt,
        finishedReason: view.finished_reason,
        error: null,
      }
    }
    case 'request':
      return { ...state, phase: 'working', error: null }
    case 'settled':
      return state.phase === 'working' ? { ...state, phase: 'ready' } : state
    case 'failed':
      return { ...state, phase: state.phase === 'finished' ? 'finished' : 'ready', error: action.error }
    case 'event':
      return applyEvent(state, action.event)
  }
}
```

`src/features/study/useStudySession.ts`:

```ts
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useReducer, useRef } from 'react'
import { api } from '../../api/client.ts'
import { ApiError } from '../../api/http.ts'
import { advanceSession } from '../../api/sse.ts'
import type { AdvanceCommand } from '../../api/types.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { initialStudyState, studyReducer, type UiError } from './studyReducer.ts'

function toUiError(error: unknown): UiError {
  if (error instanceof ApiError) return { code: error.code, message: error.message }
  return { code: 'unknown', message: 'Something went wrong. Please try again.' }
}

export function useStudySession(sessionId: string) {
  const [state, dispatch] = useReducer(studyReducer, initialStudyState)
  const queryClient = useQueryClient()
  const busy = useRef(false)
  const autoStarted = useRef(false)
  const snapshot = useQuery({
    queryKey: queryKeys.session(sessionId),
    queryFn: () => api.getSession(sessionId),
    staleTime: Infinity,
  })

  useEffect(() => {
    if (snapshot.data) dispatch({ type: 'snapshot', view: snapshot.data })
  }, [snapshot.data])

  const send = useCallback(
    async (command: AdvanceCommand) => {
      if (busy.current) return
      busy.current = true
      dispatch({ type: 'request' })
      try {
        for await (const event of advanceSession(sessionId, command)) dispatch({ type: 'event', event })
      } catch (error) {
        dispatch({ type: 'failed', error: toUiError(error) })
      } finally {
        busy.current = false
        dispatch({ type: 'settled' })
        void queryClient.invalidateQueries({ queryKey: queryKeys.progress })
      }
    },
    [sessionId, queryClient],
  )

  // Requests are deliberately not aborted on unmount: StrictMode remounts would otherwise cancel the
  // first start and race a second one into a 409.
  useEffect(() => {
    if (snapshot.data?.needs_start && !autoStarted.current) {
      autoStarted.current = true
      void send({ kind: 'start' })
    }
  }, [snapshot.data, send])

  const { refetch } = snapshot
  const retry = useCallback(async () => {
    const result = await refetch()
    if (result.data?.needs_start) await send({ kind: 'start' })
  }, [refetch, send])

  return {
    state,
    snapshotError: snapshot.error,
    snapshotPending: snapshot.isPending,
    send,
    retry,
  }
}
```

`src/features/study/LessonView.tsx`:

```tsx
import ReactMarkdown from 'react-markdown'
import type { SourceRef } from '../../api/types.ts'

interface LessonViewProps {
  lesson: string
  streaming: boolean
  sources: SourceRef[]
}

export function LessonView({ lesson, streaming, sources }: LessonViewProps) {
  if (!lesson && !streaming) return null
  return (
    <article aria-busy={streaming} className="rounded-lg border border-slate-200 bg-white p-6">
      <h2 className="sr-only">Lesson</h2>
      <div className="lesson text-slate-800">
        <ReactMarkdown>{lesson}</ReactMarkdown>
      </div>
      {streaming && <p role="status" className="mt-3 text-sm text-slate-500">Writing your lesson…</p>}
      {sources.length > 0 && (
        <div className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-500">
          <p className="font-medium">Sources</p>
          <ol className="list-decimal pl-5">
            {sources.map((source) => (
              <li key={`${source.document_id}-${source.chunk_index}`}>
                {source.filename} (part {source.chunk_index + 1})
              </li>
            ))}
          </ol>
        </div>
      )}
    </article>
  )
}
```

`src/features/study/QuestionCard.tsx`:

```tsx
import { useId, useState, type FormEvent } from 'react'
import type { Answer, QuestionEvent } from '../../api/types.ts'
import { Button } from '../../components/ui/Button.tsx'
import { TextArea } from '../../components/ui/TextArea.tsx'

interface QuestionCardProps {
  prompt: QuestionEvent
  disabled: boolean
  onSubmit: (answer: Answer) => void
}

export function QuestionCard({ prompt, disabled, onSubmit }: QuestionCardProps) {
  const headingId = useId()
  const { question } = prompt
  return (
    <section aria-labelledby={headingId} className="rounded-lg border border-indigo-200 bg-white p-6">
      <h2 id={headingId} className="mb-3 text-sm font-semibold uppercase tracking-wide text-indigo-700">
        Question {prompt.index + 1} of {prompt.total}
      </h2>
      {question.kind === 'mcq' ? (
        <MultipleChoice prompt={question.prompt} options={question.options} disabled={disabled} onSubmit={onSubmit} />
      ) : (
        <ShortAnswerInput prompt={question.prompt} criteria={question.criteria} disabled={disabled} onSubmit={onSubmit} />
      )}
    </section>
  )
}

interface MultipleChoiceProps {
  prompt: string
  options: string[]
  disabled: boolean
  onSubmit: (answer: Answer) => void
}

function MultipleChoice({ prompt, options, disabled, onSubmit }: MultipleChoiceProps) {
  const [selected, setSelected] = useState<number | null>(null)
  const name = useId()

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (selected !== null) onSubmit({ kind: 'mcq', selected_index: selected })
  }

  return (
    <form onSubmit={submit}>
      <fieldset disabled={disabled}>
        <legend className="mb-3 font-medium text-slate-900">{prompt}</legend>
        <div className="flex flex-col gap-2">
          {options.map((option, index) => (
            <label
              key={option}
              className="flex cursor-pointer items-center gap-3 rounded-md border border-slate-200 p-3 has-[:checked]:border-indigo-500 has-[:checked]:bg-indigo-50"
            >
              <input
                type="radio"
                name={name}
                value={index}
                checked={selected === index}
                onChange={() => setSelected(index)}
                className="h-4 w-4 accent-indigo-600"
              />
              <span>{option}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <Button type="submit" className="mt-4" disabled={disabled || selected === null}>Check answer</Button>
    </form>
  )
}

interface ShortAnswerInputProps {
  prompt: string
  criteria: string[]
  disabled: boolean
  onSubmit: (answer: Answer) => void
}

function ShortAnswerInput({ prompt, criteria, disabled, onSubmit }: ShortAnswerInputProps) {
  const [text, setText] = useState('')
  const trimmed = text.trim()

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (trimmed) onSubmit({ kind: 'short', text: trimmed })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <p className="font-medium text-slate-900">{prompt}</p>
      <div className="text-sm text-slate-600">
        <p>Your answer will be checked for:</p>
        <ul className="list-disc pl-5">
          {criteria.map((criterion) => <li key={criterion}>{criterion}</li>)}
        </ul>
      </div>
      <TextArea
        label="Your answer"
        rows={5}
        maxLength={2000}
        value={text}
        disabled={disabled}
        onChange={(event) => setText(event.target.value)}
        hint={`${text.length} / 2000 characters`}
      />
      <div>
        <Button type="submit" disabled={disabled || !trimmed}>Submit answer</Button>
      </div>
    </form>
  )
}
```

`src/features/study/FeedbackPanel.tsx`:

```tsx
import type { AnswerFeedback } from '../../api/types.ts'
import { formatPercent } from '../../lib/format.ts'

export function FeedbackPanel({ feedback }: { feedback: AnswerFeedback }) {
  const tone = feedback.correct ? 'border-emerald-200 bg-emerald-50' : 'border-amber-200 bg-amber-50'
  return (
    <section aria-label={`Feedback for question ${feedback.question_index + 1}`} className={`rounded-lg border p-5 ${tone}`}>
      <p className="font-semibold">
        {feedback.correct ? 'Correct' : 'Not quite'} · {formatPercent(feedback.score)}
      </p>
      <p className="mt-2">{feedback.explanation}</p>
      {feedback.misconception && (
        <p className="mt-2"><strong>Watch out:</strong> {feedback.misconception}</p>
      )}
      {feedback.criteria.length > 0 && (
        <ul className="mt-3 flex flex-col gap-1 text-sm">
          {feedback.criteria.map((criterion) => (
            <li key={criterion.criterion}>
              <strong>{criterion.met ? 'Met' : 'Missing'}:</strong> {criterion.criterion}
              {criterion.comment ? ` — ${criterion.comment}` : ''}
            </li>
          ))}
        </ul>
      )}
      {feedback.hint && <p className="mt-2 text-sm"><strong>Hint:</strong> {feedback.hint}</p>}
      {!feedback.correct && (
        <p className="mt-2 text-sm"><strong>Model answer:</strong> {feedback.correct_answer}</p>
      )}
    </section>
  )
}
```

`src/features/study/StudyPage.tsx` (Task 24 adds the decision, summary and finish panels at the marked places):

```tsx
import { Link, useParams } from 'react-router'
import type { TopicPublic } from '../../api/types.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { REASON_LABELS } from '../../lib/labels.ts'
import { FeedbackPanel } from './FeedbackPanel.tsx'
import { LessonView } from './LessonView.tsx'
import { QuestionCard } from './QuestionCard.tsx'
import { useStudySession } from './useStudySession.ts'

function TopicHeader({ topic }: { topic: TopicPublic }) {
  return (
    <header className="flex flex-col gap-1">
      <h1 className="text-2xl font-semibold">{topic.title}</h1>
      <p className="text-sm text-slate-600">
        {REASON_LABELS[topic.reason]} · {topic.difficulty} level{topic.is_review ? ' · review' : ''}
      </p>
    </header>
  )
}

export function StudyPage() {
  const { sessionId = '' } = useParams()
  const { state, snapshotError, snapshotPending, send, retry } = useStudySession(sessionId)

  if (snapshotPending) return <p className="text-slate-600">Loading your session…</p>
  if (snapshotError) {
    return (
      <Alert tone="error" title="Could not open this session">
        <p>{snapshotError.message}</p>
        <Link to="/dashboard" className="text-indigo-700 underline">Back to dashboard</Link>
      </Alert>
    )
  }

  const working = state.phase === 'working'
  const streamingLesson = working && state.prompt === null && state.feedback.length === 0
  return (
    <div className="flex flex-col gap-6">
      {state.topic && <TopicHeader topic={state.topic} />}
      <LessonView lesson={state.lesson} streaming={streamingLesson} sources={state.sources} />
      {state.feedback.map((feedback) => <FeedbackPanel key={feedback.question_index} feedback={feedback} />)}
      {/* Task 24: topic summary */}
      {state.error && (
        <Alert
          tone="error"
          title="The tutor hit a problem"
          action={<Button variant="secondary" onClick={() => void retry()}>Try again</Button>}
        >
          {state.error.message}
        </Alert>
      )}
      {state.prompt?.event === 'question' && (
        <QuestionCard
          key={state.prompt.index}
          prompt={state.prompt}
          disabled={working}
          onSubmit={(answer) => void send({ kind: 'answer', answer })}
        />
      )}
      {/* Task 24: decision panel and finished panel */}
      {working && state.prompt === null && !streamingLesson && (
        <p role="status" className="text-sm text-slate-500">The tutor is thinking…</p>
      )}
    </div>
  )
}
```

Add `{ path: '/study/:sessionId', element: <StudyPage /> }` to the protected pages in `routes.tsx`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pnpm --filter @study-tutor/web test && pnpm --filter @study-tutor/web typecheck && pnpm --filter @study-tutor/web lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web/src
git commit -m "feat(web): streaming study session with questions, feedback and resume"
```

---

### Task 24: Study session — short answers, topic summary, next-topic decision, finish

**Files:**
- Create: `src/features/study/TopicSummary.tsx`, `src/features/study/DecisionPanel.tsx`, `src/features/study/FinishedPanel.tsx`
- Modify: `src/features/study/StudyPage.tsx`
- Test: `src/features/study/StudyFlow.test.tsx`

**Interfaces:**
- Consumes: Task 23 components and hook, `FINISH_MESSAGES`, `REASON_LABELS`, `formatDate`, `formatPercent`.
- Produces: `TopicSummary({ result: TopicCompleteEvent })`, `DecisionPanel({ prompt: DecisionEvent, disabled, onDecide(action: 'continue' | 'finish') })`, `FinishedPanel({ reason: FinishReason | null })`.

- [ ] **Step 1: Write the failing tests**

`src/features/study/StudyFlow.test.tsx`:

```tsx
import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { decisionEvent, sessionView, shortEvent, topic, wrongShortFeedback } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'
import { sseResponse } from '../../test/sse.ts'

const atShortQuestion = http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
  topic, lesson: 'Lesson.', prompt: shortEvent, needs_start: false,
})))

test('short answers show rubric feedback, the topic summary and the decision', async () => {
  server.use(atShortQuestion, http.post('/api/sessions/S1/advance', async ({ request }) => {
    expect(await request.json()).toEqual({ kind: 'answer', answer: { kind: 'short', text: 'It names a value' } })
    return sseResponse([
      { event: 'feedback', feedback: wrongShortFeedback },
      { event: 'topic_complete', topic_id: 'T1', title: 'Variables', score: 0.5, mastered: false,
        next_review_at: '2026-11-07T12:00:00+00:00', misconceptions: ['Thinks variables are copies of values'] },
      decisionEvent,
    ])
  }))
  const { user } = renderApp('/study/S1')

  expect(await screen.findByText('Names a value')).toBeInTheDocument()
  const submit = screen.getByRole('button', { name: 'Submit answer' })
  expect(submit).toBeDisabled()
  await user.type(screen.getByLabelText('Your answer'), '  It names a value  ')
  await user.click(submit)

  const feedback = await screen.findByRole('region', { name: 'Feedback for question 3' })
  expect(feedback).toHaveTextContent('Not quite · 50%')
  expect(feedback).toHaveTextContent('Missing: Used later — Missing.')
  expect(feedback).toHaveTextContent('Watch out: Thinks variables are copies of values')
  expect(feedback).toHaveTextContent('Hint: Think about using the value later.')
  expect(feedback).toHaveTextContent('Model answer:')

  expect(screen.getByRole('region', { name: 'Topic complete' })).toHaveTextContent('Score 50% · Next review Nov 7, 2026')
  expect(screen.getByRole('region', { name: 'What next' })).toHaveTextContent('Up next: Conditionals (New topic)')
})

test('continuing streams the next topic', async () => {
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
      topic, lesson: 'Old lesson.', prompt: decisionEvent, needs_start: false,
    }))),
    http.post('/api/sessions/S1/advance', async ({ request }) => {
      expect(await request.json()).toEqual({ kind: 'decision', action: 'continue' })
      return sseResponse([
        { event: 'topic_started', topic: { ...topic, topic_id: 'T2', title: 'Conditionals' }, sources: [] },
        { event: 'lesson_delta', text: 'New lesson.' },
        { ...shortEvent, index: 0 },
      ])
    }),
  )
  const { user } = renderApp('/study/S1')

  await user.click(await screen.findByRole('button', { name: 'Continue' }))

  expect(await screen.findByRole('heading', { name: 'Conditionals' })).toBeInTheDocument()
  expect(screen.getByText('New lesson.')).toBeInTheDocument()
  expect(screen.queryByText('Old lesson.')).not.toBeInTheDocument()
})

test('finishing shows the closing message', async () => {
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
      topic, lesson: 'Lesson.', prompt: decisionEvent, needs_start: false,
    }))),
    http.post('/api/sessions/S1/advance', () =>
      sseResponse([{ event: 'session_finished', reason: 'learner_finished' }])),
  )
  const { user } = renderApp('/study/S1')

  await user.click(await screen.findByRole('button', { name: 'Finish for now' }))

  expect(await screen.findByText(/Your progress is saved/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Back to dashboard' })).toBeInTheDocument()
})

test('a finished session shows its reason from the snapshot', async () => {
  server.use(http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
    status: 'finished', needs_start: false, finished_reason: 'session_limit',
  }))))
  renderApp('/study/S1')

  expect(await screen.findByText(/That's a full session/)).toBeInTheDocument()
})
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pnpm --filter @study-tutor/web test -- src/features/study/StudyFlow.test.tsx`
Expected: FAIL. The short-answer test renders and submits, but the "Topic complete" region and the "Up next" text are missing. The decision and finish tests fail because there is no "Continue" or "Finish for now" button.

- [ ] **Step 3: Implement**

`src/features/study/TopicSummary.tsx`:

```tsx
import type { TopicCompleteEvent } from '../../api/types.ts'
import { formatDate, formatPercent } from '../../lib/format.ts'

export function TopicSummary({ result }: { result: TopicCompleteEvent }) {
  return (
    <section aria-label="Topic complete" className="rounded-lg border border-slate-200 bg-white p-5">
      <p className="font-semibold">
        {result.title}: {result.mastered ? 'mastered!' : 'keep practising.'}
      </p>
      <p className="mt-1 text-sm text-slate-600">
        Score {formatPercent(result.score)}
        {result.next_review_at ? ` · Next review ${formatDate(result.next_review_at)}` : ''}
      </p>
    </section>
  )
}
```

`src/features/study/DecisionPanel.tsx`:

```tsx
import type { DecisionEvent } from '../../api/types.ts'
import { Button } from '../../components/ui/Button.tsx'
import { REASON_LABELS } from '../../lib/labels.ts'

interface DecisionPanelProps {
  prompt: DecisionEvent
  disabled: boolean
  onDecide: (action: 'continue' | 'finish') => void
}

export function DecisionPanel({ prompt, disabled, onDecide }: DecisionPanelProps) {
  return (
    <section aria-label="What next" className="flex flex-col gap-3 rounded-lg border border-indigo-200 bg-white p-5">
      <p>
        Up next: <span className="font-medium">{prompt.next_topic}</span>{' '}
        <span className="text-sm text-slate-600">({REASON_LABELS[prompt.next_reason]})</span>
      </p>
      <div className="flex gap-3">
        <Button onClick={() => onDecide('continue')} disabled={disabled}>Continue</Button>
        <Button variant="secondary" onClick={() => onDecide('finish')} disabled={disabled}>Finish for now</Button>
      </div>
    </section>
  )
}
```

`src/features/study/FinishedPanel.tsx`:

```tsx
import { Link } from 'react-router'
import type { FinishReason } from '../../api/types.ts'
import { FINISH_MESSAGES } from '../../lib/labels.ts'

export function FinishedPanel({ reason }: { reason: FinishReason | null }) {
  return (
    <section aria-label="Session finished" className="flex flex-col gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-5">
      <p>{FINISH_MESSAGES[reason ?? 'learner_finished']}</p>
      <Link to="/dashboard" className="text-indigo-700 underline">Back to dashboard</Link>
    </section>
  )
}
```

In `StudyPage.tsx`, import the three components. Replace `{/* Task 24: topic summary */}` with:

```tsx
      {state.completed && <TopicSummary result={state.completed} />}
```

Replace `{/* Task 24: decision panel and finished panel */}` with:

```tsx
      {state.prompt?.event === 'decision' && (
        <DecisionPanel
          prompt={state.prompt}
          disabled={working}
          onDecide={(action) => void send({ kind: 'decision', action })}
        />
      )}
      {state.phase === 'finished' && <FinishedPanel reason={state.finishedReason} />}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pnpm --filter @study-tutor/web test && pnpm --filter @study-tutor/web typecheck && pnpm --filter @study-tutor/web lint`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web/src
git commit -m "feat(web): short answers, topic summary and next-topic decision"
```

---

### Task 25: Settings — reset, start over, delete account

**Files:**
- Create: `src/features/settings/SettingsPage.tsx`
- Modify: `src/app/routes.tsx` (`/settings`)
- Test: `src/features/settings/SettingsPage.test.tsx`

**Interfaces:**
- Consumes: `api.resetProgress`, `api.deleteAccount`, `ConfirmDialog`, `TextField`, `queryKeys`.
- Produces: `SettingsPage`. "Reset progress" (`scope=progress`) shows a success notice. "Start over" (`scope=all`) navigates to `/onboarding`. "Delete account" requires the password and then navigates to `/login`.

- [ ] **Step 1: Write the failing tests**

`src/features/settings/SettingsPage.test.tsx`:

```tsx
import { screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { learner } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'

function trackReset(scopes: (string | null)[]) {
  return http.delete('/api/progress', ({ request }) => {
    scopes.push(new URL(request.url).searchParams.get('scope'))
    return new HttpResponse(null, { status: 204 })
  })
}

test('reset progress asks for confirmation', async () => {
  const scopes: (string | null)[] = []
  server.use(trackReset(scopes))
  const { user } = renderApp('/settings')

  await user.click(await screen.findByRole('button', { name: 'Reset progress' }))
  expect(scopes).toEqual([])
  await user.click(screen.getByRole('button', { name: 'Yes, reset' }))

  expect(await screen.findByRole('status')).toHaveTextContent('Your progress has been reset.')
  expect(scopes).toEqual(['progress'])
})

test('start over goes back to onboarding', async () => {
  const scopes: (string | null)[] = []
  server.use(trackReset(scopes))
  const { user, router } = renderApp('/settings')

  await user.click(await screen.findByRole('button', { name: 'Start over' }))
  server.use(http.get('/api/auth/me', () => HttpResponse.json({ ...learner, has_profile: false })))
  await user.click(screen.getByRole('button', { name: 'Yes, start over' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/onboarding'))
  expect(scopes).toEqual(['all'])
})

test('delete account requires the right password', async () => {
  server.use(http.delete('/api/account', async ({ request }) => {
    const { password } = (await request.json()) as { password: string }
    return password === 'correct horse'
      ? new HttpResponse(null, { status: 204 })
      : HttpResponse.json({ detail: 'Password is incorrect.', code: 'invalid_input' }, { status: 422 })
  }))
  const { user, router } = renderApp('/settings')

  await user.click(await screen.findByRole('button', { name: 'Delete account' }))
  const confirm = screen.getByRole('button', { name: 'Delete forever' })
  expect(confirm).toBeDisabled()

  await user.type(screen.getByLabelText('Password'), 'wrong horse')
  await user.click(confirm)
  expect(await screen.findByText('Password is incorrect.')).toBeInTheDocument()

  await user.clear(screen.getByLabelText('Password'))
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Delete forever' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
})

test('login returns to the page the learner asked for', async () => {
  server.use(
    http.get('/api/auth/me', () =>
      HttpResponse.json({ detail: 'Please log in to continue.', code: 'unauthorized' }, { status: 401 })),
    http.post('/api/auth/login', () => HttpResponse.json(learner)),
  )
  const { user, router } = renderApp('/settings')

  await user.type(await screen.findByLabelText('Username'), 'ada')
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  server.use(http.get('/api/auth/me', () => HttpResponse.json(learner)))
  await user.click(screen.getByRole('button', { name: 'Log in' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/settings'))
  expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument()
})
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pnpm --filter @study-tutor/web test -- src/features/settings`
Expected: FAIL. The module cannot be resolved.

- [ ] **Step 3: Implement**

`src/features/settings/SettingsPage.tsx`:

```tsx
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog.tsx'
import { TextField } from '../../components/ui/TextField.tsx'

type Dialog = 'reset' | 'restart' | 'delete' | null

export function SettingsPage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [dialog, setDialog] = useState<Dialog>(null)
  const [password, setPassword] = useState('')
  const [notice, setNotice] = useState<string | null>(null)

  const reset = useMutation({
    mutationFn: (scope: 'progress' | 'all') => api.resetProgress(scope),
    onSuccess: async (_, scope) => {
      setDialog(null)
      await queryClient.invalidateQueries()
      if (scope === 'all') void navigate('/onboarding', { replace: true })
      else setNotice('Your progress has been reset.')
    },
  })

  const remove = useMutation({
    mutationFn: () => api.deleteAccount(password),
    onSuccess: () => {
      queryClient.clear()
      queryClient.setQueryData(queryKeys.me, null)
      void navigate('/login', { replace: true })
    },
  })

  function close() {
    setDialog(null)
    setPassword('')
    reset.reset()
    remove.reset()
  }

  return (
    <div className="flex flex-col gap-8">
      <h1 className="text-2xl font-semibold">Settings</h1>
      {notice && <Alert tone="success">{notice}</Alert>}

      <section className="flex flex-col gap-2 rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="font-semibold">Reset progress</h2>
        <p className="text-sm text-slate-600">Clears scores, misconceptions, review dates and sessions. Your syllabus stays.</p>
        <div><Button variant="secondary" onClick={() => setDialog('reset')}>Reset progress</Button></div>
      </section>

      <section className="flex flex-col gap-2 rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="font-semibold">Start over</h2>
        <p className="text-sm text-slate-600">Removes your progress and your syllabus so you can pick a new subject.</p>
        <div><Button variant="secondary" onClick={() => setDialog('restart')}>Start over</Button></div>
      </section>

      <section className="flex flex-col gap-2 rounded-lg border border-red-200 bg-white p-5">
        <h2 className="font-semibold text-red-800">Delete account</h2>
        <p className="text-sm text-slate-600">Permanently deletes your account and everything the tutor stored about you.</p>
        <div><Button variant="danger" onClick={() => setDialog('delete')}>Delete account</Button></div>
      </section>

      <ConfirmDialog
        open={dialog === 'reset'}
        title="Reset all progress?"
        confirmLabel="Yes, reset"
        pending={reset.isPending}
        onConfirm={() => reset.mutate('progress')}
        onCancel={close}
      >
        <p>This clears your scores and review schedule. It cannot be undone.</p>
        {reset.isError && <Alert tone="error">{reset.error.message}</Alert>}
      </ConfirmDialog>

      <ConfirmDialog
        open={dialog === 'restart'}
        title="Start over with a new subject?"
        confirmLabel="Yes, start over"
        pending={reset.isPending}
        onConfirm={() => reset.mutate('all')}
        onCancel={close}
      >
        <p>Your syllabus and all progress will be removed. It cannot be undone.</p>
        {reset.isError && <Alert tone="error">{reset.error.message}</Alert>}
      </ConfirmDialog>

      <ConfirmDialog
        open={dialog === 'delete'}
        title="Delete your account?"
        confirmLabel="Delete forever"
        pending={remove.isPending}
        confirmDisabled={password.length === 0}
        onConfirm={() => remove.mutate()}
        onCancel={close}
      >
        <p>Enter your password to confirm. This cannot be undone.</p>
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={remove.isError ? remove.error.message : null}
        />
      </ConfirmDialog>
    </div>
  )
}
```

Add `{ path: '/settings', element: <SettingsPage /> }` to the protected pages in `routes.tsx`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `make lint typecheck test` (repo root)
Expected: PASS for the backend and frontend.

- [ ] **Step 5: Manual end-to-end check with real Ollama**

Run `make dev` (with `ollama serve` running and `qwen3:4b` pulled). In a browser at `http://localhost:5173`:
1. Register, then enter subject "Python" and goals "Automate spreadsheets". A syllabus appears.
2. Go to the dashboard and click "Study now". The lesson streams in, followed by question 1.
3. Answer all three questions, choose "Finish for now", and check that the dashboard shows the attempt and a next review date.
4. Start another session, reload the page mid-question, and check that the same question and earlier feedback come back.
5. Stop and restart `make dev`, log in again, and check that the progress is still there.

- [ ] **Step 6: Commit**

```bash
git add apps/web/src
git commit -m "feat(web): settings with reset, start over and account deletion"
```
