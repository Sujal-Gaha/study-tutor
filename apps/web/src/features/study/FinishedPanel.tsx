import { Link } from 'react-router'
import type { FinishReason } from '../../api/types.ts'
import { FINISH_MESSAGES } from '../../lib/labels.ts'

export function FinishedPanel({ reason }: { reason: FinishReason | null }) {
  return (
    <section aria-label="Session finished" className="flex flex-col gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-5">
      <p>{FINISH_MESSAGES[reason ?? 'learner_finished']}</p>
      <Link to="/dashboard" className="inline-flex min-h-11 items-center self-start text-indigo-700 underline">Back to dashboard</Link>
    </section>
  )
}
