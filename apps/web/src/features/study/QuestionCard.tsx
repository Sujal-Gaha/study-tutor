import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import type { Answer, QuestionEvent } from '../../api/types.ts'
import { Button } from '../../components/ui/Button.tsx'
import { TextArea } from '../../components/ui/TextArea.tsx'
import { Markdown } from '../../components/Markdown.tsx'

interface QuestionCardProps {
  prompt: QuestionEvent
  disabled: boolean
  focusOnMount?: boolean
  onSubmit: (answer: Answer) => void
}

export function QuestionCard({ prompt, disabled, focusOnMount = false, onSubmit }: QuestionCardProps) {
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const focusAtMount = useRef(focusOnMount)
  // The next question streams in right after the feedback, which has already taken focus so its result
  // is read first. The question claims focus only when nothing holds it, as after Try again.
  useEffect(() => {
    const active = document.activeElement
    if (focusAtMount.current && (active === null || active === document.body)) heading.current?.focus()
  }, [])

  const { question } = prompt
  return (
    <section aria-labelledby={headingId} className="rounded-lg border border-indigo-200 bg-white p-6 wrap-anywhere">
      <h2
        id={headingId}
        ref={heading}
        tabIndex={-1}
        className="mb-3 text-sm font-semibold uppercase tracking-wide text-indigo-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
      >
        Question {prompt.index + 1} of {prompt.total}
      </h2>
      {question.kind === 'mcq' ? (
        <MultipleChoice prompt={question.prompt} options={question.options} disabled={disabled} onSubmit={onSubmit} />
      ) : (
        <ShortAnswerInput prompt={question.prompt} criteria={question.criteria} disabled={disabled} onSubmit={onSubmit} />
      )}
    </section>
  )
}

interface MultipleChoiceProps {
  prompt: string
  options: string[]
  disabled: boolean
  onSubmit: (answer: Answer) => void
}

function MultipleChoice({ prompt, options, disabled, onSubmit }: MultipleChoiceProps) {
  const [selected, setSelected] = useState<number | null>(null)
  const name = useId()

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (selected !== null) onSubmit({ kind: 'mcq', selected_index: selected })
  }

  return (
    <form onSubmit={submit}>
      <fieldset disabled={disabled} className="min-w-0">
        <legend className="mb-3 max-w-full font-medium text-slate-900">
          <Markdown content={prompt} inline />
        </legend>
        <div className="flex flex-col gap-2">
          {options.map((option, index) => (
            <label
              key={index}
              className="flex cursor-pointer items-center gap-3 rounded-md border border-slate-200 p-3 has-[:checked]:border-indigo-500 has-[:checked]:bg-indigo-50"
            >
              <input
                type="radio"
                name={name}
                value={index}
                checked={selected === index}
                onChange={() => setSelected(index)}
                className="h-4 w-4 shrink-0 accent-indigo-600"
              />
              <span className="min-w-0">
                <Markdown content={option} inline />
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <Button type="submit" className="mt-4" disabled={disabled || selected === null}>Check answer</Button>
    </form>
  )
}

interface ShortAnswerInputProps {
  prompt: string
  criteria: string[]
  disabled: boolean
  onSubmit: (answer: Answer) => void
}

function ShortAnswerInput({ prompt, criteria, disabled, onSubmit }: ShortAnswerInputProps) {
  const [text, setText] = useState('')
  const trimmed = text.trim()

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (trimmed) onSubmit({ kind: 'short', text: trimmed })
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <div className="font-medium text-slate-900">
        <Markdown content={prompt} inline />
      </div>
      <div className="text-sm text-slate-600">
        <p>Your answer will be checked for:</p>
        <ul className="list-disc pl-5">
          {criteria.map((criterion) => (
            <li key={criterion}>
              <Markdown content={criterion} inline />
            </li>
          ))}
        </ul>
      </div>
      <TextArea
        label="Your answer"
        rows={5}
        maxLength={2000}
        value={text}
        disabled={disabled}
        onChange={(event) => setText(event.target.value)}
        hint={`${text.length} / 2000 characters`}
      />
      <div>
        <Button type="submit" disabled={disabled || !trimmed}>Submit answer</Button>
      </div>
    </form>
  )
}
