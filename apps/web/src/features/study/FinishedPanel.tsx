import type { Ref } from 'react'
import { Link } from 'react-router'
import type { FinishReason } from '../../api/types.ts'
import { FINISH_MESSAGES } from '../../lib/labels.ts'

interface FinishedPanelProps {
  reason: FinishReason | null
  headingRef?: Ref<HTMLHeadingElement>
}

export function FinishedPanel({ reason, headingRef }: FinishedPanelProps) {
  return (
    <section aria-label="Session finished" className="flex flex-col gap-3 rounded-lg border border-emerald-200 dark:border-emerald-800/60 bg-emerald-50 dark:bg-emerald-950/50 p-5">
      {/* Focus target when the session ends; Tailwind's preflight leaves this h2 at body size. */}
      <h2
        ref={headingRef}
        tabIndex={-1}
        className="focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      >
        {FINISH_MESSAGES[reason ?? 'learner_finished']}
      </h2>
      <Link to="/dashboard" className="inline-flex min-h-11 items-center self-start text-primary-text underline">Back to dashboard</Link>
    </section>
  )
}
