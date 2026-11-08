import { screen, waitFor } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { queryKeys } from '../../app/queryKeys.ts'
import { learner, progress } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'

const anonymous = http.get('/api/auth/me', () =>
  HttpResponse.json({ detail: 'Please log in to continue.', code: 'unauthorized' }, { status: 401 }))

test('registering sends new learners to onboarding', async () => {
  server.use(anonymous, http.post('/api/auth/register', async ({ request }) => {
    expect(await request.json()).toEqual({ username: 'ada', password: 'correct horse' })
    return HttpResponse.json({ ...learner, has_profile: false }, { status: 201 })
  }))
  const { user, router } = renderApp('/register')

  await user.type(await screen.findByLabelText('Username'), 'ada')
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Create account' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/onboarding'))
})

test('shows validation errors without calling the API', async () => {
  server.use(anonymous)
  const { user } = renderApp('/register')

  await user.click(await screen.findByRole('button', { name: 'Create account' }))

  expect(screen.getAllByRole('alert').map((a) => a.textContent)).toEqual([
    'Use 3 to 32 letters, numbers, dots, dashes or underscores.',
    'Use at least 8 characters.',
  ])
})

test('shows the API message when login fails', async () => {
  server.use(anonymous, http.post('/api/auth/login', () =>
    HttpResponse.json({ detail: 'Incorrect username or password.', code: 'unauthorized' }, { status: 401 })))
  const { user } = renderApp('/login')

  await user.type(await screen.findByLabelText('Username'), 'ada')
  await user.type(screen.getByLabelText('Password'), 'wrong horse')
  await user.click(screen.getByRole('button', { name: 'Log in' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect username or password.')
})

test('logging in as another learner never shows the previous learner\'s cached data', async () => {
  server.use(
    anonymous,
    http.post('/api/auth/login', () => HttpResponse.json({ ...learner, id: 'L2', username: 'grace' })),
    http.get('/api/progress', async () => {
      await delay(100)
      return HttpResponse.json(progress)
    }),
  )
  const { user, router, queryClient } = renderApp('/login')
  // What an expired cookie leaves behind: the previous learner's data, with the session already gone.
  queryClient.setQueryData(queryKeys.progress, { ...progress, subject: 'Learner A subject' })

  await user.type(await screen.findByLabelText('Username'), 'grace')
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Log in' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/dashboard'))
  expect(screen.queryByText('Learner A subject')).not.toBeInTheDocument()
  expect(await screen.findByRole('heading', { name: progress.subject })).toBeInTheDocument()
  expect(screen.queryByText('Learner A subject')).not.toBeInTheDocument()
})

test('registering as another learner never keeps the previous learner\'s cached data', async () => {
  server.use(
    anonymous,
    http.post('/api/auth/register', () =>
      HttpResponse.json({ ...learner, id: 'L2', username: 'grace', has_profile: false }, { status: 201 })),
  )
  const { user, router, queryClient } = renderApp('/register')
  queryClient.setQueryData(queryKeys.progress, { ...progress, subject: 'Learner A subject' })
  queryClient.setQueryData(queryKeys.documents, [])

  await user.type(await screen.findByLabelText('Username'), 'grace')
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Create account' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/onboarding'))
  expect(queryClient.getQueryData(queryKeys.progress)).toBeUndefined()
  expect(queryClient.getQueryData(queryKeys.documents)).toBeUndefined()
  expect(queryClient.getQueryData(queryKeys.me)).toMatchObject({ id: 'L2' })
})

test('the links between login and register meet the 44px tap target', async () => {
  server.use(anonymous)
  const { router } = renderApp('/register')

  // The short "Log in" text alone is about 40px wide.
  expect(await screen.findByRole('link', { name: 'Log in' })).toHaveClass('min-h-11', 'min-w-11', 'justify-center')
  await router.navigate('/login')
  expect(await screen.findByRole('link', { name: 'Create an account' })).toHaveClass('min-h-11', 'min-w-11')
})
