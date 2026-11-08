import type { components } from '@study-tutor/api-types'

type Schemas = components['schemas']

export type HealthResponse = Schemas['HealthResponse']
export type LearnerOut = Schemas['LearnerOut']
export type ProfileOut = Schemas['ProfileOut']
export type DocumentOut = Schemas['DocumentOut']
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
