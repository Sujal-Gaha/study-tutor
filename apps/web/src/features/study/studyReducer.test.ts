import { expect, test } from 'vitest'
import { correctFeedback, decisionEvent, mcqEvent, sessionView, topic } from '../../test/fixtures.ts'
import type { TutorEvent } from '../../api/types.ts'
import { initialStudyState, studyReducer, type StudyState } from './studyReducer.ts'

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

const topicComplete: TutorEvent = {
  event: 'topic_complete', topic_id: 'T1', title: 'Variables', score: 1, mastered: true,
  next_review_at: '2026-11-07T12:00:00+00:00', misconceptions: [],
}

function run(from: StudyState, events: TutorEvent[]): StudyState {
  let state = studyReducer(from, { type: 'request' })
  for (const event of events) state = studyReducer(state, { type: 'event', event })
  return studyReducer(state, { type: 'settled' })
}

const asking = studyReducer(initialStudyState, { type: 'snapshot', view: sessionView({ prompt: mcqEvent, needs_start: false }) })
const deciding = studyReducer(initialStudyState, { type: 'snapshot', view: sessionView({ prompt: decisionEvent, needs_start: false }) })

test('an answer whose stream closes with no events surfaces an error and drops the stale question', () => {
  const state = run(asking, [])

  expect(state).toMatchObject({ phase: 'ready', prompt: null, error: { code: 'stream_incomplete' } })
})

test('an answer whose stream closes after the feedback surfaces an error', () => {
  const state = run(asking, [{ event: 'feedback', feedback: correctFeedback }])

  expect(state).toMatchObject({ phase: 'ready', error: { code: 'stream_incomplete' } })
})

test('a decision whose stream closes with no events surfaces an error and drops the stale decision', () => {
  const state = run(deciding, [])

  expect(state).toMatchObject({ phase: 'ready', prompt: null, error: { code: 'stream_incomplete' } })
})

test('a decision whose stream closes before the next question surfaces an error', () => {
  const state = run(deciding, [{ event: 'topic_started', topic, sources: [] }, { event: 'lesson_delta', text: 'Intro' }])

  expect(state).toMatchObject({ phase: 'ready', error: { code: 'stream_incomplete' } })
})

test('a run is judged by its own events, not the previous run', () => {
  const first = run(initialStudyState, [{ event: 'topic_started', topic, sources: [] }, mcqEvent])
  expect(first.error).toBeNull()

  expect(run(first, []).error).toMatchObject({ code: 'stream_incomplete' })
})

test.each([
  ['answer, feedback, next question', asking, [{ event: 'feedback', feedback: correctFeedback }, { ...mcqEvent, index: 1 }]],
  ['last answer, feedback, topic complete, decision', asking, [{ event: 'feedback', feedback: correctFeedback }, topicComplete, decisionEvent]],
  ['continue, new topic, lesson, question', deciding, [{ event: 'topic_started', topic, sources: [] }, { event: 'lesson_delta', text: 'Intro' }, mcqEvent]],
  ['finish', deciding, [{ event: 'session_finished', reason: 'learner_finished' }]],
] satisfies [string, StudyState, TutorEvent[]][])('a complete run settles cleanly: %s', (_name, from, events) => {
  const state = run(from, events)

  expect(state.error).toBeNull()
  expect(state.phase).toBe(events.at(-1)?.event === 'session_finished' ? 'finished' : 'ready')
})

test('a request rejected before the stream settles with that error, not an incomplete stream', () => {
  let state = studyReducer(asking, { type: 'request' })
  state = studyReducer(state, { type: 'failed', error: { code: 'conflict', message: 'Stale.' } })
  state = studyReducer(state, { type: 'settled' })

  expect(state.error).toEqual({ code: 'conflict', message: 'Stale.' })
})
