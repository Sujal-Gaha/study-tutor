import type { DecisionEvent } from '../../api/types.ts'
import { Button } from '../../components/ui/Button.tsx'
import { REASON_LABELS } from '../../lib/labels.ts'

interface DecisionPanelProps {
  prompt: DecisionEvent
  disabled: boolean
  onDecide: (action: 'continue' | 'finish') => void
}

export function DecisionPanel({ prompt, disabled, onDecide }: DecisionPanelProps) {
  return (
    <section aria-label="What next" className="flex flex-col gap-3 rounded-lg border border-indigo-200 bg-white p-5 wrap-anywhere">
      <p>
        Up next: <span className="font-medium">{prompt.next_topic}</span>{' '}
        <span className="text-sm text-slate-600">({REASON_LABELS[prompt.next_reason]})</span>
      </p>
      <div className="flex flex-wrap gap-3">
        <Button onClick={() => onDecide('continue')} disabled={disabled}>Continue</Button>
        <Button variant="secondary" onClick={() => onDecide('finish')} disabled={disabled}>Finish for now</Button>
      </div>
    </section>
  )
}
