import { useMutation, useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { REASON_LABELS } from '../../lib/labels.ts'
import { TopicList } from './TopicList.tsx'

export function DashboardPage() {
  const navigate = useNavigate()
  const progress = useQuery({ queryKey: queryKeys.progress, queryFn: api.getProgress })
  const start = useMutation({
    mutationFn: api.startSession,
    onSuccess: (session) => void navigate(`/study/${session.session_id}`),
  })

  if (progress.isPending) return <p className="text-slate-600">Loading your progress…</p>
  if (progress.isError) {
    return (
      <Alert
        tone="error"
        title="Could not load your progress"
        action={<Button variant="secondary" onClick={() => void progress.refetch()}>Try again</Button>}
      >
        {progress.error.message}
      </Alert>
    )
  }

  const data = progress.data
  const percent = data.total_topics ? Math.round((data.mastered_count / data.total_topics) * 100) : 0
  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-3">
        <h1 className="text-2xl font-semibold">{data.subject}</h1>
        <div
          role="progressbar"
          aria-label="Topics mastered"
          aria-valuemin={0}
          aria-valuemax={data.total_topics}
          aria-valuenow={data.mastered_count}
          className="h-2 w-full overflow-hidden rounded-full bg-slate-200"
        >
          <div className="h-full bg-indigo-600" style={{ width: `${percent}%` }} />
        </div>
        <p className="text-sm text-slate-600">{data.mastered_count} of {data.total_topics} topics mastered</p>
      </section>

      <section data-testid="recommendation" className="flex flex-col gap-3 rounded-lg border border-indigo-200 bg-white p-5">
        <h2 className="text-lg font-semibold">Next up</h2>
        {data.recommendation ? (
          <p>
            <span className="font-medium">{data.recommendation.title}</span>{' '}
            <span className="text-sm text-slate-600">· {REASON_LABELS[data.recommendation.reason]}</span>
          </p>
        ) : (
          <p className="text-slate-700">You're all caught up. Reviews will appear here when they're due.</p>
        )}
        {start.isError && <Alert tone="error">{start.error.message}</Alert>}
        <div>
          <Button onClick={() => start.mutate()} loading={start.isPending}>Study now</Button>
        </div>
      </section>

      <TopicList topics={data.topics} />
    </div>
  )
}
