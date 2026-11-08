import type { AnswerFeedback } from '../../api/types.ts'
import { formatPercent } from '../../lib/format.ts'

export function FeedbackPanel({ feedback }: { feedback: AnswerFeedback }) {
  const tone = feedback.correct ? 'border-emerald-200 bg-emerald-50' : 'border-amber-200 bg-amber-50'
  return (
    <section aria-label={`Feedback for question ${feedback.question_index + 1}`} className={`rounded-lg border p-5 ${tone}`}>
      <p className="font-semibold">
        {feedback.correct ? 'Correct' : 'Not quite'} · {formatPercent(feedback.score)}
      </p>
      <p className="mt-2">{feedback.explanation}</p>
      {feedback.misconception && (
        <p className="mt-2"><strong>Watch out:</strong> {feedback.misconception}</p>
      )}
      {feedback.criteria.length > 0 && (
        <ul className="mt-3 flex flex-col gap-1 text-sm">
          {feedback.criteria.map((criterion) => (
            <li key={criterion.criterion}>
              <strong>{criterion.met ? 'Met' : 'Missing'}:</strong> {criterion.criterion}
              {criterion.comment ? ` — ${criterion.comment}` : ''}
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
