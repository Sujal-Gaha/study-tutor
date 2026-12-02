import { useEffect, useRef, useState, type Ref } from 'react'
import { Link, useParams } from 'react-router'
import type { TopicPublic } from '../../api/types.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { focusWasDropped } from '../../lib/focus.ts'
import { REASON_LABELS } from '../../lib/labels.ts'
import { DecisionPanel } from './DecisionPanel.tsx'
import { FeedbackPanel } from './FeedbackPanel.tsx'
import { FinishedPanel } from './FinishedPanel.tsx'
import { LessonView } from './LessonView.tsx'
import { QuestionCard } from './QuestionCard.tsx'
import { TopicSummary } from './TopicSummary.tsx'
import { useStudySession } from './useStudySession.ts'

function TopicHeader({ topic, headingRef }: { topic: TopicPublic; headingRef: Ref<HTMLHeadingElement> }) {
  return (
    <header className="flex flex-col gap-1">
      <h1
        ref={headingRef}
        tabIndex={-1}
        className="text-2xl font-semibold wrap-anywhere focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      >
        {topic.title}
      </h1>
      <p className="text-sm text-muted-foreground">
        {REASON_LABELS[topic.reason]} · {topic.difficulty} level{topic.is_review ? ' · review' : ''}
      </p>
    </header>
  )
}

export function StudyPage() {
  const { sessionId = '' } = useParams()
  const { state, snapshotError, snapshotPending, send, retry } = useStudySession(sessionId)
  // Set by the learner's own answer, so results and questions loaded with the page or a new topic's
  // lesson never move focus on their own.
  const [followAnswers, setFollowAnswers] = useState(false)
  const topicHeading = useRef<HTMLHeadingElement>(null)
  const finishedHeading = useRef<HTMLHeadingElement>(null)
  // The pressed Continue, Finish for now or Try again button unmounts, so what it brings in takes focus.
  const focusAfterDecision = useRef(false)
  const focusAfterRetry = useRef(false)
  const topicId = state.topic?.topic_id
  const finished = state.phase === 'finished'

  // Waits for the next topic or the end of the session, not for the click.
  useEffect(() => {
    if (!focusAfterDecision.current) return
    const target = finished ? finishedHeading.current : topicHeading.current
    if (!target) return
    focusAfterDecision.current = false
    target.focus()
  }, [topicId, finished])

  useEffect(() => {
    if (!focusAfterRetry.current || state.error) return
    const target = finished ? finishedHeading.current : topicHeading.current
    // A retry that has to start the session gets its heading only once the topic streams in.
    if (!target) return
    focusAfterRetry.current = false
    // Restored feedback or a restored question may already have taken focus.
    if (focusWasDropped()) target.focus()
  }, [state.error, topicId, finished])

  // A failed request spends its flag, so a topic that arrives later does not take focus.
  useEffect(() => {
    if (!state.error) return
    focusAfterDecision.current = false
    focusAfterRetry.current = false
  }, [state.error])

  if (snapshotPending) return <p className="text-muted-foreground">Loading your session…</p>
  if (snapshotError) {
    return (
      <Alert tone="error" title="Could not open this session">
        <p>{snapshotError.message}</p>
        <Link to="/dashboard" className="inline-flex min-h-11 items-center text-primary-text underline">Back to dashboard</Link>
      </Alert>
    )
  }

  const { prompt } = state
  const working = state.phase === 'working'
  const streamingLesson = working && prompt === null && state.feedback.length === 0
  return (
    <div className="flex flex-col gap-6">
      {state.topic && <TopicHeader topic={state.topic} headingRef={topicHeading} />}
      <LessonView lesson={state.lesson} streaming={streamingLesson} sources={state.sources} />
      {state.feedback.map((feedback) => (
        <FeedbackPanel key={feedback.question_index} feedback={feedback} focusOnMount={followAnswers} />
      ))}
      {state.completed && <TopicSummary result={state.completed} />}
      {state.error && (
        <Alert
          tone="error"
          title="The tutor hit a problem"
          action={
            <Button
              variant="secondary"
              onClick={() => {
                focusAfterRetry.current = true
                void retry()
              }}
            >
              Try again
            </Button>
          }
        >
          {state.error.message}
        </Alert>
      )}
      {prompt?.event === 'question' && (
        <QuestionCard
          key={prompt.index}
          prompt={prompt}
          disabled={working}
          focusOnMount={followAnswers}
          onSubmit={(answer) => {
            setFollowAnswers(true)
            focusAfterDecision.current = false
            void send({ kind: 'answer', question_index: prompt.index, answer })
          }}
        />
      )}
      {prompt?.event === 'decision' && (
        <DecisionPanel
          prompt={prompt}
          disabled={working}
          onDecide={(action) => {
            setFollowAnswers(false)
            focusAfterDecision.current = true
            void send({ kind: 'decision', action })
          }}
        />
      )}
      {finished && <FinishedPanel reason={state.finishedReason} headingRef={finishedHeading} />}
      {working && !streamingLesson && (
        <p role="status" className="text-sm text-muted-foreground">The tutor is thinking…</p>
      )}
    </div>
  )
}
