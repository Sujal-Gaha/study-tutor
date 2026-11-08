import { Link, useParams } from 'react-router'
import type { TopicPublic } from '../../api/types.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { REASON_LABELS } from '../../lib/labels.ts'
import { DecisionPanel } from './DecisionPanel.tsx'
import { FeedbackPanel } from './FeedbackPanel.tsx'
import { FinishedPanel } from './FinishedPanel.tsx'
import { LessonView } from './LessonView.tsx'
import { QuestionCard } from './QuestionCard.tsx'
import { TopicSummary } from './TopicSummary.tsx'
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

  const { prompt } = state
  const working = state.phase === 'working'
  const streamingLesson = working && prompt === null && state.feedback.length === 0
  return (
    <div className="flex flex-col gap-6">
      {state.topic && <TopicHeader topic={state.topic} />}
      <LessonView lesson={state.lesson} streaming={streamingLesson} sources={state.sources} />
      {state.feedback.map((feedback) => <FeedbackPanel key={feedback.question_index} feedback={feedback} />)}
      {state.completed && <TopicSummary result={state.completed} />}
      {state.error && (
        <Alert
          tone="error"
          title="The tutor hit a problem"
          action={<Button variant="secondary" onClick={() => void retry()}>Try again</Button>}
        >
          {state.error.message}
        </Alert>
      )}
      {prompt?.event === 'question' && (
        <QuestionCard
          key={prompt.index}
          prompt={prompt}
          disabled={working}
          onSubmit={(answer) => void send({ kind: 'answer', question_index: prompt.index, answer })}
        />
      )}
      {prompt?.event === 'decision' && (
        <DecisionPanel
          prompt={prompt}
          disabled={working}
          onDecide={(action) => void send({ kind: 'decision', action })}
        />
      )}
      {state.phase === 'finished' && <FinishedPanel reason={state.finishedReason} />}
      {working && !streamingLesson && (
        <p role="status" className="text-sm text-slate-500">The tutor is thinking…</p>
      )}
    </div>
  )
}
