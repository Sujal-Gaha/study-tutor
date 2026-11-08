import { screen, waitFor } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { learner, profile } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'

const noProfile = http.get('/api/auth/me', () => HttpResponse.json({ ...learner, has_profile: false }))

test('drafts and shows a syllabus', async () => {
  server.use(noProfile, http.put('/api/profile', async ({ request }) => {
    expect(await request.json()).toEqual({ subject: 'Python', goals: 'Automate small tasks' })
    return HttpResponse.json(profile)
  }))
  const { user, router } = renderApp('/onboarding')

  await user.type(await screen.findByLabelText('Subject'), 'Python')
  await user.type(screen.getByLabelText('Your goals'), 'Automate small tasks')
  await user.click(screen.getByRole('button', { name: 'Draft my syllabus' }))

  const list = await screen.findByRole('list', { name: 'Syllabus' })
  expect(list).toHaveTextContent('Variables')
  expect(list).toHaveTextContent('Loops')

  // The cached learner was updated to has_profile: true, so RequireAuth lets the dashboard through.
  await user.click(screen.getByRole('button', { name: 'Go to dashboard' }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/dashboard'))
})

test('validates the form', async () => {
  server.use(noProfile)
  const { user } = renderApp('/onboarding')

  await user.type(await screen.findByLabelText('Subject'), 'P')
  await user.click(screen.getByRole('button', { name: 'Draft my syllabus' }))

  expect(screen.getAllByRole('alert').map((a) => a.textContent)).toEqual([
    'Use 2 to 100 characters.',
    'Describe your goals in 5 to 500 characters.',
  ])
})

test('keeps the form and explains model errors', async () => {
  server.use(noProfile, http.put('/api/profile', () => HttpResponse.json(
    { detail: 'The tutor model is unavailable. Check that Ollama is running.', code: 'llm_unavailable' },
    { status: 503 },
  )))
  const { user } = renderApp('/onboarding')

  await user.type(await screen.findByLabelText('Subject'), 'Python')
  await user.type(screen.getByLabelText('Your goals'), 'Automate small tasks')
  await user.click(screen.getByRole('button', { name: 'Draft my syllabus' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('Check that Ollama is running')
  expect(screen.getByLabelText('Subject')).toHaveValue('Python')
})

test('learners with a profile go to the dashboard', async () => {
  const { router } = renderApp('/onboarding')
  await waitFor(() => expect(router.state.location.pathname).toBe('/dashboard'))
})

test('a long unbroken subject and topic titles wrap instead of widening the page', async () => {
  // The subject is learner input of up to 100 characters with no guaranteed break points.
  const subject = 'x'.repeat(100)
  const title = 'y'.repeat(100)
  server.use(noProfile, http.put('/api/profile', () => HttpResponse.json({
    ...profile, subject, topics: [{ ...profile.topics[0]!, title }],
  })))
  const { user } = renderApp('/onboarding')

  await user.type(await screen.findByLabelText('Subject'), subject)
  await user.type(screen.getByLabelText('Your goals'), 'Automate small tasks')
  await user.click(screen.getByRole('button', { name: 'Draft my syllabus' }))

  expect(await screen.findByRole('heading', { name: `Your syllabus for ${subject}` })).toHaveClass('wrap-anywhere')
  expect(screen.getByRole('listitem')).toHaveClass('wrap-anywhere')
  expect(screen.getByRole('listitem')).toHaveTextContent(title)
})

test('the submit button says what it is doing while the syllabus is drafted', async () => {
  server.use(noProfile, http.put('/api/profile', async () => {
    await delay('infinite')
    return HttpResponse.json(profile)
  }))
  const { user } = renderApp('/onboarding')

  await user.type(await screen.findByLabelText('Subject'), 'Python')
  await user.type(screen.getByLabelText('Your goals'), 'Automate small tasks')
  await user.click(screen.getByRole('button', { name: 'Draft my syllabus' }))

  expect(await screen.findByRole('button', { name: 'Drafting your syllabus…' })).toBeDisabled()
})
