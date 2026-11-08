import { screen, waitFor } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { correctFeedback, decisionEvent, mcqEvent, progress, sessionView, topic } from '../../test/fixtures.ts'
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
      expect(await request.json()).toEqual({
        kind: 'answer', question_index: 0, answer: { kind: 'mcq', selected_index: 0 },
      })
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

test('returning to a session shows the current question without starting again', async () => {
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView())),
    http.post('/api/sessions/S1/advance', () => sseResponse(lessonEvents)),
  )
  const { router } = renderApp('/study/S1')
  expect(await screen.findByText('What does count = 3 do?')).toBeInTheDocument()

  await router.navigate('/dashboard')
  expect(await screen.findByRole('heading', { name: progress.subject })).toBeInTheDocument()

  let posts = 0
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
      topic, lesson: 'A variable names a value.', prompt: mcqEvent, needs_start: false,
    }))),
    http.post('/api/sessions/S1/advance', () => {
      posts += 1
      return HttpResponse.json({ detail: 'Waiting for your response.', code: 'conflict' }, { status: 409 })
    }),
  )
  await router.navigate('/study/S1')

  expect(await screen.findByText('What does count = 3 do?')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(posts).toBe(0)
})

test('after a failed answer only try again is offered, and it brings the question back', async () => {
  let posts = 0
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
      topic, lesson: 'A variable names a value.', prompt: mcqEvent, needs_start: false,
    }))),
    http.post('/api/sessions/S1/advance', () => {
      posts += 1
      return sseResponse([{ event: 'error', code: 'llm_unavailable', detail: 'Grading failed.' }])
    }),
  )
  const { user } = renderApp('/study/S1')

  await user.click(await screen.findByRole('radio', { name: 'Stores 3' }))
  await user.click(screen.getByRole('button', { name: 'Check answer' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Grading failed.')
  expect(screen.queryByRole('button', { name: 'Check answer' })).not.toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Try again' }))

  await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
  expect(await screen.findByRole('button', { name: 'Check answer' })).toBeInTheDocument()
  expect(screen.getByText('What does count = 3 do?')).toBeInTheDocument()
  expect(posts).toBe(1)
})

test('shows that the tutor is working while an answer is graded', async () => {
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
      topic, lesson: 'A variable names a value.', prompt: mcqEvent, needs_start: false,
    }))),
    http.post('/api/sessions/S1/advance', async () => {
      await delay(100)
      return sseResponse([{ event: 'feedback', feedback: correctFeedback }])
    }),
  )
  const { user } = renderApp('/study/S1')

  await user.click(await screen.findByRole('radio', { name: 'Stores 3' }))
  await user.click(screen.getByRole('button', { name: 'Check answer' }))

  expect(await screen.findByText('The tutor is thinking…')).toBeInTheDocument()
  expect(await screen.findByRole('region', { name: 'Feedback for question 1' })).toBeInTheDocument()
})

test('a stream that ends before the question offers try again, which resumes the session', async () => {
  let posts = 0
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView())),
    http.post('/api/sessions/S1/advance', () => {
      posts += 1
      return posts === 1
        ? sseResponse([lessonEvents[0]!, lessonEvents[1]!])
        : sseResponse(lessonEvents)
    }),
  )
  const { user } = renderApp('/study/S1')

  expect(await screen.findByRole('alert')).toHaveTextContent('The connection closed before the tutor finished.')
  expect(screen.getByText('variable')).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByText('What does count = 3 do?')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(posts).toBe(2)
})

test('after a disconnect the question the server reached in the meantime is shown without starting again', async () => {
  let posts = 0
  let gets = 0
  server.use(
    http.get('/api/sessions/S1', () => {
      gets += 1
      return HttpResponse.json(gets === 1
        ? sessionView()
        : sessionView({ topic, lesson: 'A variable names a value.', prompt: mcqEvent, needs_start: false }))
    }),
    http.post('/api/sessions/S1/advance', () => {
      posts += 1
      return sseResponse([lessonEvents[0]!, lessonEvents[1]!])
    }),
  )
  const { user } = renderApp('/study/S1')

  await user.click(await screen.findByRole('button', { name: 'Try again' }))

  expect(await screen.findByText('What does count = 3 do?')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(posts).toBe(1)
})

test('a failed refetch on retry shows the error and does not start an already started session', async () => {
  let posts = 0
  let gets = 0
  server.use(
    http.get('/api/sessions/S1', () => {
      gets += 1
      return gets === 1
        ? HttpResponse.json(sessionView())
        : HttpResponse.json({ detail: 'Could not load the session.', code: 'internal_error' }, { status: 500 })
    }),
    http.post('/api/sessions/S1/advance', () => {
      posts += 1
      return sseResponse([lessonEvents[0]!, lessonEvents[1]!, { event: 'error', code: 'llm_unavailable', detail: 'Down.' }])
    }),
  )
  const { user } = renderApp('/study/S1')

  expect(await screen.findByRole('alert')).toHaveTextContent('Down.')
  await user.click(screen.getByRole('button', { name: 'Try again' }))

  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Could not load the session.'))
  expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  expect(gets).toBe(2)
  expect(posts).toBe(1)
})

test('an answer whose stream closes with no events offers try again, which shows the server question', async () => {
  let posts = 0
  let gets = 0
  const nextQuestion = { ...mcqEvent, index: 1, question: { ...mcqEvent.question, prompt: 'Second question?' } }
  server.use(
    http.get('/api/sessions/S1', () => {
      gets += 1
      return HttpResponse.json(sessionView({
        topic, lesson: 'A variable names a value.', needs_start: false,
        ...(gets === 1 ? { prompt: mcqEvent } : { prompt: nextQuestion, feedback: [correctFeedback] }),
      }))
    }),
    http.post('/api/sessions/S1/advance', () => {
      posts += 1
      return sseResponse([])
    }),
  )
  const { user } = renderApp('/study/S1')

  await user.click(await screen.findByRole('radio', { name: 'Stores 3' }))
  await user.click(screen.getByRole('button', { name: 'Check answer' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('The connection closed before the tutor finished.')
  expect(screen.queryByRole('button', { name: 'Check answer' })).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByText('Second question?')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(posts).toBe(1)
})

test('a decision whose stream closes with no events offers try again, which restores the decision', async () => {
  let posts = 0
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
      topic, lesson: 'A variable names a value.', prompt: decisionEvent, needs_start: false,
    }))),
    http.post('/api/sessions/S1/advance', () => {
      posts += 1
      return sseResponse([])
    }),
  )
  const { user } = renderApp('/study/S1')

  await user.click(await screen.findByRole('button', { name: 'Continue' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('The connection closed before the tutor finished.')
  expect(screen.queryByRole('button', { name: 'Continue' })).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByRole('button', { name: 'Continue' })).toBeEnabled()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(posts).toBe(1)
})
