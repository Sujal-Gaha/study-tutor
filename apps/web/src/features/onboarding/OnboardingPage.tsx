import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import type { LearnerOut } from '../../api/types.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { useMe } from '../../app/useMe.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { TextArea } from '../../components/ui/TextArea.tsx'
import { TextField } from '../../components/ui/TextField.tsx'

interface ProfileErrors {
  subject?: string
  goals?: string
}

function validate(subject: string, goals: string): ProfileErrors {
  const errors: ProfileErrors = {}
  const s = subject.trim()
  const g = goals.trim()
  if (s.length < 2 || s.length > 100) errors.subject = 'Use 2 to 100 characters.'
  if (g.length < 5 || g.length > 500) errors.goals = 'Describe your goals in 5 to 500 characters.'
  return errors
}

export function OnboardingPage() {
  const me = useMe()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [subject, setSubject] = useState('')
  const [goals, setGoals] = useState('')
  const [errors, setErrors] = useState<ProfileErrors>({})
  const create = useMutation({
    mutationFn: () => api.createProfile(subject.trim(), goals.trim()),
    onSuccess: (created) => {
      queryClient.setQueryData(queryKeys.profile, created)
      // Update the cached learner directly; a refetch could race and still report has_profile: false.
      queryClient.setQueryData<LearnerOut | null>(queryKeys.me, (current) =>
        current ? { ...current, has_profile: true } : current,
      )
    },
  })

  if (me.data?.has_profile && !create.data) return <Navigate to="/dashboard" replace />

  if (create.data) {
    return (
      <section className="flex flex-col gap-6">
        <h1 className="text-2xl font-semibold wrap-anywhere">Your syllabus for {create.data.subject}</h1>
        <ol aria-label="Syllabus" className="flex flex-col gap-3">
          {create.data.topics.map((topic) => (
            <li key={topic.id} className="rounded-md border border-border bg-card p-4 wrap-anywhere">
              <p className="font-medium">{topic.position + 1}. {topic.title}</p>
              <p className="text-sm text-muted-foreground">{topic.summary}</p>
            </li>
          ))}
        </ol>
        <Button onClick={() => void navigate('/dashboard')}>Go to dashboard</Button>
      </section>
    )
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const found = validate(subject, goals)
    setErrors(found)
    if (Object.keys(found).length === 0) create.mutate()
  }

  return (
    <section className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">What do you want to learn?</h1>
        <p className="mt-1 text-muted-foreground">The tutor drafts a short syllabus from your subject and goals.</p>
      </div>
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <TextField
          label="Subject"
          value={subject}
          onChange={(event) => setSubject(event.target.value)}
          error={errors.subject}
          hint="For example: Python, organic chemistry, music theory."
          disabled={create.isPending}
        />
        <TextArea
          label="Your goals"
          rows={4}
          value={goals}
          onChange={(event) => setGoals(event.target.value)}
          error={errors.goals}
          hint="What should you be able to do when you're done?"
          disabled={create.isPending}
        />
        {create.isPending && (
          <p role="status" className="text-sm text-muted-foreground">
            Drafting your syllabus. This can take up to a minute with a local model.
          </p>
        )}
        {create.isError && <Alert tone="error">{create.error.message}</Alert>}
        <Button type="submit" loading={create.isPending} loadingLabel="Drafting my syllabus…">Draft my syllabus</Button>
      </form>
    </section>
  )
}
