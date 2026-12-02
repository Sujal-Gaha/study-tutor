import type { TopicCompleteEvent } from '../../api/types.ts'
import { formatDate, formatPercent } from '../../lib/format.ts'

export function TopicSummary({ result }: { result: TopicCompleteEvent }) {
  return (
    <section aria-label="Topic complete" className="rounded-lg border border-border bg-card p-5 wrap-anywhere">
      <p className="font-semibold">
        {result.title}: {result.mastered ? 'mastered!' : 'keep practising.'}
      </p>
      <p className="mt-1 text-sm text-muted-foreground">
        Score {formatPercent(result.score)}
        {result.next_review_at ? ` · Next review ${formatDate(result.next_review_at)}` : ''}
      </p>
    </section>
  )
}
