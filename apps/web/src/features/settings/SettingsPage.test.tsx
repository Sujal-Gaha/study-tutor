import { screen, waitFor } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { learner } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'

function trackReset(scopes: (string | null)[]) {
  return http.delete('/api/progress', ({ request }) => {
    scopes.push(new URL(request.url).searchParams.get('scope'))
    return new HttpResponse(null, { status: 204 })
  })
}

test('reset progress asks for confirmation', async () => {
  const scopes: (string | null)[] = []
  server.use(trackReset(scopes))
  const { user } = renderApp('/settings')

  await user.click(await screen.findByRole('button', { name: 'Reset progress' }))
  expect(scopes).toEqual([])
  await user.click(screen.getByRole('button', { name: 'Yes, reset' }))

  expect(await screen.findByRole('status')).toHaveTextContent('Your progress has been reset.')
  expect(scopes).toEqual(['progress'])
})

test('start over goes back to onboarding', async () => {
  const scopes: (string | null)[] = []
  server.use(trackReset(scopes))
  const { user, router } = renderApp('/settings')

  await user.click(await screen.findByRole('button', { name: 'Start over' }))
  server.use(http.get('/api/auth/me', () => HttpResponse.json({ ...learner, has_profile: false })))
  await user.click(screen.getByRole('button', { name: 'Yes, start over' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/onboarding'))
  expect(scopes).toEqual(['all'])
})

test('delete account requires the right password', async () => {
  server.use(http.delete('/api/account', async ({ request }) => {
    const { password } = (await request.json()) as { password: string }
    return password === 'correct horse'
      ? new HttpResponse(null, { status: 204 })
      : HttpResponse.json({ detail: 'Password is incorrect.', code: 'invalid_input' }, { status: 422 })
  }))
  const { user, router } = renderApp('/settings')

  await user.click(await screen.findByRole('button', { name: 'Delete account' }))
  const confirm = screen.getByRole('button', { name: 'Delete forever' })
  expect(confirm).toBeDisabled()

  await user.type(screen.getByLabelText('Password'), 'wrong horse')
  await user.click(confirm)
  expect(await screen.findByText('Password is incorrect.')).toBeInTheDocument()

  await user.clear(screen.getByLabelText('Password'))
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Delete forever' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
})

test('login returns to the page the learner asked for', async () => {
  server.use(
    http.get('/api/auth/me', () =>
      HttpResponse.json({ detail: 'Please log in to continue.', code: 'unauthorized' }, { status: 401 })),
    http.post('/api/auth/login', () => HttpResponse.json(learner)),
  )
  const { user, router } = renderApp('/settings')

  await user.type(await screen.findByLabelText('Username'), 'ada')
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  server.use(http.get('/api/auth/me', () => HttpResponse.json(learner)))
  await user.click(screen.getByRole('button', { name: 'Log in' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/settings'))
  expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument()
})

const busy = { detail: 'A study request is still running. Wait for it to finish, then try again.', code: 'conflict' }

test('reset shows why it was refused while a study request is running', async () => {
  server.use(http.delete('/api/progress', () => HttpResponse.json(busy, { status: 409 })))
  const { user } = renderApp('/settings')

  await user.click(await screen.findByRole('button', { name: 'Reset progress' }))
  await user.click(screen.getByRole('button', { name: 'Yes, reset' }))

  expect(await screen.findByRole('alert')).toHaveTextContent(busy.detail)
})

test('delete account shows why it was refused while a study request is running', async () => {
  server.use(http.delete('/api/account', () => HttpResponse.json(busy, { status: 409 })))
  const { user, router } = renderApp('/settings')

  await user.click(await screen.findByRole('button', { name: 'Delete account' }))
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Delete forever' }))

  expect(await screen.findByText(busy.detail)).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/settings')
})

const hang = async () => {
  await delay('infinite')
  return new HttpResponse(null, { status: 204 })
}

test('reset says what it is doing while it runs', async () => {
  server.use(http.delete('/api/progress', hang))
  const { user } = renderApp('/settings')

  await user.click(await screen.findByRole('button', { name: 'Reset progress' }))
  await user.click(screen.getByRole('button', { name: 'Yes, reset' }))

  expect(await screen.findByRole('button', { name: 'Resetting progress…' })).toBeDisabled()
})

test('start over says what it is doing while it runs', async () => {
  server.use(http.delete('/api/progress', hang))
  const { user } = renderApp('/settings')

  await user.click(await screen.findByRole('button', { name: 'Start over' }))
  await user.click(screen.getByRole('button', { name: 'Yes, start over' }))

  expect(await screen.findByRole('button', { name: 'Starting over…' })).toBeDisabled()
})

test('delete account says what it is doing while it runs', async () => {
  server.use(http.delete('/api/account', hang))
  const { user } = renderApp('/settings')

  await user.click(await screen.findByRole('button', { name: 'Delete account' }))
  await user.type(screen.getByLabelText('Password'), 'correct horse')
  await user.click(screen.getByRole('button', { name: 'Delete forever' }))

  expect(await screen.findByRole('button', { name: 'Deleting your account…' })).toBeDisabled()
})
