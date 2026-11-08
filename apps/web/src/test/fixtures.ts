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
