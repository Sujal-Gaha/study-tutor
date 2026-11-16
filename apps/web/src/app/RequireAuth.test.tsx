import { screen, waitFor } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { expect, onTestFinished, test } from 'vitest'
import { learner } from '../test/fixtures.ts'
import { renderWithRoutes } from '../test/render.tsx'
import { server } from '../test/server.ts'
import { Layout } from './Layout.tsx'
import { queryKeys } from './queryKeys.ts'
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

test('says what is loading while the account is fetched', async () => {
  server.use(http.get('/api/auth/me', async () => {
    await delay('infinite')
    return HttpResponse.json(learner)
  }))

  renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByText('Loading your account…')).toBeInTheDocument()
})

test('a successful retry moves focus to the main content', async () => {
  let calls = 0
  server.use(http.get('/api/auth/me', () => {
    calls += 1
    return calls === 1 ? HttpResponse.json({ detail: 'Down', code: 'x' }, { status: 503 }) : HttpResponse.json(learner)
  }))
  const { user } = renderWithRoutes(tree, '/dashboard')

  await user.click(await screen.findByRole('button', { name: 'Try again' }))

  expect(await screen.findByText('dashboard content')).toBeInTheDocument()
  expect(screen.getByRole('main')).toHaveFocus()
})

test('the account loaded with the page leaves focus alone', async () => {
  renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByText('dashboard content')).toBeInTheDocument()
  expect(document.body).toHaveFocus()
})

test('a long model name wraps instead of widening the page', async () => {
  const model = 'hf.co/' + 'm'.repeat(80) + ':Q4_K_M'
  server.use(http.get('/api/health', () => HttpResponse.json({ status: 'ok', model })))
  renderWithRoutes(tree, '/dashboard')

  const footer = (await screen.findByText(`Model: ${model}`)).closest('footer')
  expect(footer).toHaveClass('wrap-anywhere')
  expect(footer).toHaveClass('px-4')
})

const accountDown = () => HttpResponse.json({ detail: 'Down', code: 'x' }, { status: 503 })

test('a retry that fails again puts focus back on try again', async () => {
  server.use(http.get('/api/auth/me', async () => {
    await delay(20)
    return accountDown()
  }))
  const { user } = renderWithRoutes(tree, '/dashboard')

  await user.click(await screen.findByRole('button', { name: 'Try again' }))
  // The alert and its button leave while the refetch runs.
  expect(await screen.findByText('Loading your account…')).toBeInTheDocument()

  await waitFor(() => expect(screen.getByRole('button', { name: 'Try again' })).toHaveFocus())
})

test('after a failed retry a later load and navigation leave focus alone', async () => {
  let calls = 0
  server.use(http.get('/api/auth/me', () => {
    calls += 1
    return accountDown()
  }))
  const { user, router, queryClient } = renderWithRoutes(tree, '/dashboard')

  await user.click(await screen.findByRole('button', { name: 'Try again' }))
  await waitFor(() => expect(calls).toBe(2))
  expect(await screen.findByRole('alert')).toHaveTextContent('Down')
  queryClient.setQueryData(queryKeys.me, learner)
  expect(await screen.findByText('dashboard content')).toBeInTheDocument()
  await router.navigate('/onboarding')

  expect(await screen.findByText('onboarding content')).toBeInTheDocument()
  expect(screen.getByRole('main')).not.toHaveFocus()
})

test('a retry leaves focus where the learner moved it while the account loaded', async () => {
  let calls = 0
  server.use(http.get('/api/auth/me', async () => {
    calls += 1
    if (calls === 1) return accountDown()
    await delay(50)
    return HttpResponse.json(learner)
  }))
  const { user } = renderWithRoutes(tree, '/dashboard')
  const elsewhere = document.body.appendChild(document.createElement('button'))
  onTestFinished(() => elsewhere.remove())

  await user.click(await screen.findByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('Loading your account…')).toBeInTheDocument()
  elsewhere.focus()

  expect(await screen.findByText('dashboard content')).toBeInTheDocument()
  expect(elsewhere).toHaveFocus()
})

test('a successful retry that redirects to onboarding moves focus to the main content', async () => {
  let calls = 0
  server.use(http.get('/api/auth/me', () => {
    calls += 1
    return calls === 1 ? accountDown() : HttpResponse.json({ ...learner, has_profile: false })
  }))
  const { user } = renderWithRoutes(tree, '/dashboard')

  await user.click(await screen.findByRole('button', { name: 'Try again' }))

  expect(await screen.findByText('onboarding content')).toBeInTheDocument()
  expect(screen.getByRole('main')).toHaveFocus()
})

test('the main content takes focus only for the retry and not after it is left', async () => {
  let calls = 0
  server.use(http.get('/api/auth/me', () => {
    calls += 1
    return calls === 1 ? accountDown() : HttpResponse.json(learner)
  }))
  const { user } = renderWithRoutes(tree, '/dashboard')

  await user.click(await screen.findByRole('button', { name: 'Try again' }))
  const main = await screen.findByRole('main')
  await waitFor(() => expect(main).toHaveFocus())
  await user.tab()

  expect(main).not.toHaveFocus()
  // Focusable only while it holds the retry's focus, so a click on blank space cannot focus it later.
  expect(main).not.toHaveAttribute('tabindex')
})

test('the main content is not focusable on a normal load', async () => {
  renderWithRoutes(tree, '/dashboard')

  expect(await screen.findByText('dashboard content')).toBeInTheDocument()
  expect(screen.getByRole('main')).not.toHaveAttribute('tabindex')
})
