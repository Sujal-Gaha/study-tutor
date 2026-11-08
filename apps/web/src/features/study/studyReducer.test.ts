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

test('an error drops the stale question so only a refetch can continue', () => {
  let state = studyReducer(initialStudyState, { type: 'snapshot', view: sessionView({ prompt: mcqEvent, needs_start: false }) })
  state = studyReducer(state, { type: 'request' })
  state = studyReducer(state, { type: 'event', event: { event: 'error', code: 'llm_unavailable', detail: 'Down' } })
  state = studyReducer(state, { type: 'settled' })
  expect(state).toMatchObject({ prompt: null, error: { code: 'llm_unavailable' } })

  state = studyReducer(state, { type: 'snapshot', view: sessionView({ prompt: mcqEvent, needs_start: false }) })
  expect(state).toMatchObject({ prompt: mcqEvent, error: null })
})

test('a rejected request drops the stale question too', () => {
  let state = studyReducer(initialStudyState, { type: 'snapshot', view: sessionView({ prompt: mcqEvent, needs_start: false }) })
  state = studyReducer(state, { type: 'failed', error: { code: 'conflict', message: 'Stale.' } })
  expect(state).toMatchObject({ prompt: null, error: { code: 'conflict' } })
})

test('a stream that settles without a question, decision, finish or error surfaces an error', () => {
  let state = studyReducer(initialStudyState, { type: 'request' })
  state = studyReducer(state, { type: 'event', event: { event: 'topic_started', topic, sources: [] } })
  state = studyReducer(state, { type: 'event', event: { event: 'lesson_delta', text: 'A variable' } })
  state = studyReducer(state, { type: 'settled' })

  expect(state).toMatchObject({
    phase: 'ready',
    lesson: 'A variable',
    prompt: null,
    error: { code: 'stream_incomplete', message: 'The connection closed before the tutor finished. Try again.' },
  })
})

test('settling keeps the error that already explains why a stream stopped', () => {
  let state = studyReducer(initialStudyState, { type: 'request' })
  state = studyReducer(state, { type: 'failed', error: { code: 'network_error', message: 'Offline.' } })
  state = studyReducer(state, { type: 'settled' })

  expect(state.error).toEqual({ code: 'network_error', message: 'Offline.' })
})
