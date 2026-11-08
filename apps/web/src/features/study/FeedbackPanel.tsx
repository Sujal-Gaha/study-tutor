import { useEffect, useRef } from 'react'
import type { AnswerFeedback } from '../../api/types.ts'
import { formatPercent } from '../../lib/format.ts'

interface FeedbackPanelProps {
  feedback: AnswerFeedback
  focusOnMount?: boolean
}

export function FeedbackPanel({ feedback, focusOnMount = false }: FeedbackPanelProps) {
  const heading = useRef<HTMLHeadingElement>(null)
  // Only the mount decides: the flag turns on at the next answer, which must not pull focus back to
  // feedback that was restored with the page.
  const focusAtMount = useRef(focusOnMount)
  // The answered question unmounts as this appears, so focus would fall to the page and the result
  // would never be read out.
  useEffect(() => {
    if (focusAtMount.current) heading.current?.focus()
  }, [])

  const tone = feedback.correct ? 'border-emerald-200 bg-emerald-50' : 'border-amber-200 bg-amber-50'
  return (
    <section aria-label={`Feedback for question ${feedback.question_index + 1}`} className={`rounded-lg border p-5 wrap-anywhere ${tone}`}>
      <h2
        ref={heading}
        tabIndex={-1}
        className="font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
      >
        {feedback.correct ? 'Correct' : 'Not quite'} · {formatPercent(feedback.score)}
      </h2>
      <p className="mt-2">{feedback.explanation}</p>
      {feedback.misconception && (
        <p className="mt-2"><strong>Watch out:</strong> {feedback.misconception}</p>
      )}
      {feedback.criteria.length > 0 && (
        <ul className="mt-3 flex flex-col gap-1 text-sm">
          {feedback.criteria.map((criterion) => (
            <li key={criterion.criterion}>
              <strong>{criterion.met ? 'Met' : 'Missing'}:</strong> {criterion.criterion}
              {criterion.comment ? ` (${criterion.comment})` : ''}
            </li>
          ))}
        </ul>
      )}
      {feedback.hint && <p className="mt-2 text-sm"><strong>Hint:</strong> {feedback.hint}</p>}
      {!feedback.correct && (
        <p className="mt-2 text-sm"><strong>Model answer:</strong> {feedback.correct_answer}</p>
      )}
    </section>
  )
}
