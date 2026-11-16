import { screen } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { decisionEvent, mcqEvent, sessionView, shortEvent, topic, wrongShortFeedback } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'
import { sseResponse } from '../../test/sse.ts'

const atShortQuestion = http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
  topic, lesson: 'Lesson.', prompt: shortEvent, needs_start: false,
})))

test('short answers show rubric feedback, the topic summary and the decision', async () => {
  server.use(atShortQuestion, http.post('/api/sessions/S1/advance', async ({ request }) => {
    expect(await request.json()).toEqual({
      kind: 'answer', question_index: 2, answer: { kind: 'short', text: 'It names a value' },
    })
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
  expect(feedback).toHaveTextContent('Missing: Used later (Missing.)')
  expect(feedback.textContent).not.toContain('\u2014')
  expect(feedback).toHaveTextContent('Watch out: Thinks variables are copies of values')
  expect(feedback).toHaveTextContent('Hint: Think about using the value later.')
  expect(feedback).toHaveTextContent('Model answer:')
  // The answered question is gone, so the result takes focus and is read out.
  expect(screen.getByRole('heading', { name: 'Not quite · 50%' })).toHaveFocus()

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

test('feedback and the question restored with the page leave focus alone', async () => {
  server.use(http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
    topic, lesson: 'Lesson.', feedback: [wrongShortFeedback], prompt: { ...mcqEvent, index: 2 }, needs_start: false,
  }))))
  renderApp('/study/S1')

  expect(await screen.findByRole('region', { name: 'Feedback for question 3' })).toBeInTheDocument()
  expect(screen.getByText('Question 3 of 3')).toBeInTheDocument()
  expect(document.body).toHaveFocus()
})

test('after an answer the next question does not take focus from the feedback', async () => {
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
      topic, lesson: 'Lesson.', prompt: shortEvent, needs_start: false,
    }))),
    http.post('/api/sessions/S1/advance', () => sseResponse([
      { event: 'feedback', feedback: wrongShortFeedback },
      { ...mcqEvent, index: 3, total: 4 },
    ])),
  )
  const { user } = renderApp('/study/S1')

  await user.type(await screen.findByLabelText('Your answer'), 'It names a value')
  await user.click(screen.getByRole('button', { name: 'Submit answer' }))

  expect(await screen.findByText('Question 4 of 4')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Not quite · 50%' })).toHaveFocus()
})

test('continue moves focus to the next topic heading', async () => {
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
      topic, lesson: 'Old lesson.', prompt: decisionEvent, needs_start: false,
    }))),
    http.post('/api/sessions/S1/advance', () => sseResponse([
      { event: 'topic_started', topic: { ...topic, topic_id: 'T2', title: 'Conditionals' }, sources: [] },
      { event: 'lesson_delta', text: 'New lesson.' },
      { ...shortEvent, index: 0 },
    ])),
  )
  const { user } = renderApp('/study/S1')

  // The topic heading restored with the page does not take focus on its own.
  expect(await screen.findByRole('heading', { name: 'Variables' })).not.toHaveFocus()
  await user.click(screen.getByRole('button', { name: 'Continue' }))

  expect(await screen.findByRole('heading', { name: 'Conditionals' })).toHaveFocus()
  // The new topic's first question streams in after the heading and leaves it in focus.
  expect(await screen.findByText('Explain a variable.')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Conditionals' })).toHaveFocus()
})

test('finish for now moves focus to the closing message', async () => {
  server.use(
    http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
      topic, lesson: 'Lesson.', prompt: decisionEvent, needs_start: false,
    }))),
    http.post('/api/sessions/S1/advance', () =>
      sseResponse([{ event: 'session_finished', reason: 'learner_finished' }])),
  )
  const { user } = renderApp('/study/S1')

  await user.click(await screen.findByRole('button', { name: 'Finish for now' }))

  expect(await screen.findByRole('heading', { name: /Your progress is saved/ })).toHaveFocus()
})

test('a session restored as finished leaves focus alone', async () => {
  server.use(http.get('/api/sessions/S1', () => HttpResponse.json(sessionView({
    status: 'finished', needs_start: false, finished_reason: 'session_limit',
  }))))
  renderApp('/study/S1')

  expect(await screen.findByText(/That's a full session/)).toBeInTheDocument()
  expect(document.body).toHaveFocus()
})

test('a successful try again moves focus to the restored topic heading', async () => {
  let gets = 0
  server.use(
    http.get('/api/sessions/S1', () => {
      gets += 1
      return HttpResponse.json(sessionView({
        topic, lesson: 'Lesson.', needs_start: false, prompt: gets === 1 ? shortEvent : decisionEvent,
      }))
    }),
    http.post('/api/sessions/S1/advance', () =>
      sseResponse([{ event: 'error', code: 'llm_unavailable', detail: 'Grading failed.' }])),
  )
  const { user } = renderApp('/study/S1')

  await user.type(await screen.findByLabelText('Your answer'), 'It names a value')
  await user.click(screen.getByRole('button', { name: 'Submit answer' }))
  await user.click(await screen.findByRole('button', { name: 'Try again' }))

  expect(await screen.findByRole('button', { name: 'Continue' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Variables' })).toHaveFocus()
})

test('a continue that fails does not pull focus to a topic that arrives later', async () => {
  let gets = 0
  server.use(
    http.get('/api/sessions/S1', async () => {
      gets += 1
      if (gets === 1) {
        return HttpResponse.json(sessionView({ topic, lesson: 'Old lesson.', prompt: decisionEvent, needs_start: false }))
      }
      await delay(50)
      return HttpResponse.json(sessionView({
        topic: { ...topic, topic_id: 'T2', title: 'Conditionals' }, lesson: 'New lesson.', prompt: shortEvent, needs_start: false,
      }))
    }),
    http.post('/api/sessions/S1/advance', () =>
      sseResponse([{ event: 'error', code: 'llm_unavailable', detail: 'Down.' }])),
  )
  const { user } = renderApp('/study/S1')

  await user.click(await screen.findByRole('button', { name: 'Continue' }))
  await user.click(await screen.findByRole('button', { name: 'Try again' }))
  // While the snapshot loads the learner moves on to something else.
  const nav = screen.getByRole('link', { name: 'Study material' })
  nav.focus()

  expect(await screen.findByRole('heading', { name: 'Conditionals' })).toBeInTheDocument()
  expect(nav).toHaveFocus()
})
