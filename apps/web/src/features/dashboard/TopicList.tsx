import type { TopicProgressOut } from '../../api/types.ts'
import { formatDate, formatPercent } from '../../lib/format.ts'

function statusOf(topic: TopicProgressOut): { label: string; className: string } {
  if (topic.review_due) return { label: 'Review due', className: 'bg-amber-100 text-amber-900' }
  if (topic.mastered) return { label: 'Mastered', className: 'bg-emerald-100 text-emerald-900' }
  if (topic.attempts === 0) return { label: 'Not started', className: 'bg-slate-100 text-slate-700' }
  return { label: 'In progress', className: 'bg-sky-100 text-sky-900' }
}

export function TopicList({ topics }: { topics: TopicProgressOut[] }) {
  return (
    <section aria-labelledby="topics-heading" className="flex flex-col gap-3">
      <h2 id="topics-heading" className="text-lg font-semibold">Topics</h2>
      <ul className="flex flex-col gap-3">
        {topics.map((topic) => {
          const status = statusOf(topic)
          const titleId = `topic-${topic.topic_id}`
          return (
            <li key={topic.topic_id} aria-labelledby={titleId} className="rounded-md border border-slate-200 bg-white p-4 wrap-anywhere">
              <div className="flex flex-wrap items-center gap-2">
                <p id={titleId} className="min-w-0 font-medium">{topic.title}</p>
                <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${status.className}`}>{status.label}</span>
              </div>
              <p className="text-sm text-slate-600">{topic.summary}</p>
              <div className="mt-2 flex flex-wrap gap-4 text-xs text-slate-500">
                {topic.last_score !== null && <span>Last score {formatPercent(topic.last_score)}</span>}
                {topic.due_at && <span>Next review {formatDate(topic.due_at)}</span>}
              </div>
              {topic.misconceptions.length > 0 && (
                <details className="mt-1 text-sm">
                  <summary className="cursor-pointer py-3 text-slate-700">Things to watch ({topic.misconceptions.length})</summary>
                  <ul className="mt-1 list-disc pl-5 text-slate-600">
                    {topic.misconceptions.map((item) => <li key={item}>{item}</li>)}
                  </ul>
                </details>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
