import { screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { learner } from '../../test/fixtures.ts'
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
