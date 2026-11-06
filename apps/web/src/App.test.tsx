import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import App from './App.tsx'

function renderApp() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>,
  )
}

test('shows API status and model from the health endpoint', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    Response.json({ status: 'ok', model: 'qwen3:4b' }),
  )

  renderApp()

  expect(await screen.findByText('API ok, model qwen3:4b')).toBeInTheDocument()
})

test('shows a hint when the API is unreachable', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(null, { status: 502 }))

  renderApp()

  expect(await screen.findByText(/API unreachable/)).toBeInTheDocument()
})
