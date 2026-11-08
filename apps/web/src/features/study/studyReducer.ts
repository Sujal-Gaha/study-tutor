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
      // The question on screen may no longer match the server, so only "Try again" (a refetch) continues.
      return { ...state, prompt: null, error: { code: event.code, message: event.detail } }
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
      if (state.phase !== 'working') return state
      // Every complete run ends in a question, a decision, a finish or an error, so anything else means
      // the connection dropped. Without this the learner would see a partial lesson and no way forward.
      if (state.prompt === null && state.error === null) return { ...state, phase: 'ready', error: STREAM_INCOMPLETE }
      return { ...state, phase: 'ready' }
    case 'failed':
      return {
        ...state,
        phase: state.phase === 'finished' ? 'finished' : 'ready',
        prompt: null,
        error: action.error,
      }
    case 'event':
      return applyEvent(state, action.event)
  }
}
