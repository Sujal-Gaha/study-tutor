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
    <section aria-label="Session finished" className="flex flex-col gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-5">
      {/* Focus target when the learner finishes; preflight keeps a heading the size of body text. */}
      <h2
        ref={headingRef}
        tabIndex={-1}
        className="focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
      >
        {FINISH_MESSAGES[reason ?? 'learner_finished']}
      </h2>
      <Link to="/dashboard" className="inline-flex min-h-11 items-center self-start text-indigo-700 underline">Back to dashboard</Link>
    </section>
  )
}
