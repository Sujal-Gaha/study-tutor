import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { progress, sessionView } from '../../test/fixtures.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'

test('shows progress, recommendation and topic states', async () => {
  renderApp('/dashboard')

  expect(await screen.findByRole('heading', { name: 'Python' })).toBeInTheDocument()
  expect(screen.getByRole('progressbar', { name: 'Topics mastered' })).toHaveAttribute('aria-valuenow', '1')
  expect(screen.getByText('1 of 3 topics mastered')).toBeInTheDocument()
  expect(screen.getByTestId('recommendation')).toHaveTextContent('Conditionals')
  expect(screen.getByTestId('recommendation')).toHaveTextContent('New topic')

  const loops = screen.getByRole('listitem', { name: 'Loops' })
  expect(within(loops).getByText('Review due')).toBeInTheDocument()
  expect(within(loops).getByText('Last score 33%')).toBeInTheDocument()
  expect(within(loops).getByText('Thinks range(3) includes 3')).toBeInTheDocument()
  expect(within(screen.getByRole('listitem', { name: 'Variables' })).getByText('Mastered')).toBeInTheDocument()
  expect(within(screen.getByRole('listitem', { name: 'Conditionals' })).getByText('Not started')).toBeInTheDocument()
})

test('starts a session', async () => {
  server.use(
    http.post('/api/sessions', () => HttpResponse.json({ session_id: 'S9', resumed: false })),
    http.get('/api/sessions/S9', () => HttpResponse.json(sessionView({ session_id: 'S9', needs_start: false }))),
  )
  const { user, router } = renderApp('/dashboard')

  await user.click(await screen.findByRole('button', { name: 'Study now' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/study/S9'))
})

test('celebrates when everything is caught up', async () => {
  server.use(http.get('/api/progress', () => HttpResponse.json({ ...progress, recommendation: null })))
  renderApp('/dashboard')

  expect(await screen.findByText(/You're all caught up/)).toBeInTheDocument()
})

test('offers a retry when progress fails to load', async () => {
  server.use(http.get('/api/progress', () =>
    HttpResponse.json({ detail: 'Database unavailable', code: 'internal_error' }, { status: 500 })))
  renderApp('/dashboard')

  expect(await screen.findByRole('alert')).toHaveTextContent('Database unavailable')
  expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
})
