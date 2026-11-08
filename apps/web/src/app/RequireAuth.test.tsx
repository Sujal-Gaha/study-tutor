import { screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { learner } from '../test/fixtures.ts'
import { renderWithRoutes } from '../test/render.tsx'
import { server } from '../test/server.ts'
import { Layout } from './Layout.tsx'
import { RequireAuth } from './RequireAuth.tsx'

const tree = [
  { path: '/login', element: <p>login page</p> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <Layout />,
        children: [
          { path: '/dashboard', element: <p>dashboard content</p> },
          { path: '/onboarding', element: <p>onboarding content</p> },
        ],
      },
    ],
  },
]

test('redirects anonymous visitors to login', async () => {
  server.use(http.get('/api/auth/me', () =>
    HttpResponse.json({ detail: 'Please log in to continue.', code: 'unauthorized' }, { status: 401 })))

  const { router } = renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByText('login page')).toBeInTheDocument()
  expect(router.state.location.state).toEqual({ from: '/dashboard' })
})

test('sends learners without a profile to onboarding', async () => {
  server.use(http.get('/api/auth/me', () => HttpResponse.json({ ...learner, has_profile: false })))

  renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByText('onboarding content')).toBeInTheDocument()
})

test('shows the layout, model and logs out', async () => {
  server.use(http.post('/api/auth/logout', () => new HttpResponse(null, { status: 204 })))
  const { user, router } = renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByText('dashboard content')).toBeInTheDocument()
  expect(screen.getByText('ada')).toBeInTheDocument()
  expect(await screen.findByText('Model: qwen3:4b')).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Log out' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
})

test('offers a retry when the account cannot be loaded', async () => {
  server.use(http.get('/api/auth/me', () => HttpResponse.json({ detail: 'Down', code: 'x' }, { status: 503 })))

  renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByRole('alert')).toHaveTextContent('Down')
  expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
})

test('keeps the learner signed in and shows an alert when logout fails', async () => {
  server.use(http.post('/api/auth/logout', () =>
    HttpResponse.json({ detail: 'Service unavailable', code: 'unavailable' }, { status: 503 })))
  const { user, router, queryClient } = renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByText('dashboard content')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Log out' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('Could not log out. Service unavailable')
  expect(screen.getByText('dashboard content')).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/dashboard')
  expect(queryClient.getQueryData(['me'])).toEqual(learner)
})

test('goes to login when logout finds the session already gone', async () => {
  server.use(http.post('/api/auth/logout', () =>
    HttpResponse.json({ detail: 'Please log in to continue.', code: 'unauthorized' }, { status: 401 })))
  const { user, router } = renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByText('dashboard content')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Log out' }))

  await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
})
