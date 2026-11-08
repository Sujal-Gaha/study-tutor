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
  // Whether the current run reached a question, decision, finish or error; a stale prompt cannot tell us.
  reachedEnd: boolean
}

export type StudyAction =
  | { type: 'snapshot'; view: SessionView }
  | { type: 'event'; event: TutorEvent }
  | { type: 'request' }
  | { type: 'settled' }
  | { type: 'failed'; error: UiError }

const STREAM_INCOMPLETE: UiError = {
  code: 'stream_incomplete',
  message: 'The connection closed before the tutor finished. Try again.',
}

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
  reachedEnd: false,
}

function applyEvent(state: StudyState, event: TutorEvent): StudyState {
  switch (event.event) {
    case 'topic_started':
      return { ...state, topic: event.topic, sources: event.sources, lesson: '', feedback: [], prompt: null, completed: null }
    case 'lesson_delta':
      return { ...state, lesson: state.lesson + event.text }
    case 'question':
      return { ...state, prompt: event, reachedEnd: true }
    case 'feedback':
      return { ...state, feedback: [...state.feedback, event.feedback], prompt: null }
    case 'topic_complete':
      return { ...state, completed: event }
    case 'decision':
      return { ...state, prompt: event, reachedEnd: true }
    case 'session_finished':
      return { ...state, phase: 'finished', prompt: null, finishedReason: event.reason, reachedEnd: true }
    case 'error':
      // The question on screen may no longer match the server, so only "Try again" (a refetch) continues.
      return { ...state, prompt: null, error: { code: event.code, message: event.detail }, reachedEnd: true }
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
      return { ...state, phase: 'working', error: null, reachedEnd: false }
    case 'settled':
      if (state.phase !== 'working') return state
      // Every complete run ends in a question, a decision, a finish or an error, so anything else means
      // the connection dropped. The prompt on screen is the previous one, so it cannot be used to tell,
      // and it is dropped because the server may have moved on; only "Try again" (a refetch) continues.
      if (!state.reachedEnd && state.error === null) {
        return { ...state, phase: 'ready', prompt: null, error: STREAM_INCOMPLETE }
      }
      return { ...state, phase: 'ready' }
    case 'failed':
      return {
        ...state,
        phase: state.phase === 'finished' ? 'finished' : 'ready',
        prompt: null,
        error: action.error,
        reachedEnd: true,
      }
    case 'event':
      return applyEvent(state, action.event)
  }
}
