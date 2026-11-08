import { QueryClientProvider, useQuery } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { api } from '../api/client.ts'
import { learner } from '../test/fixtures.ts'
import { server } from '../test/server.ts'
import { createQueryClient } from './queryClient.ts'
import { queryKeys } from './queryKeys.ts'

function Progress() {
  const progress = useQuery({ queryKey: queryKeys.progress, queryFn: api.getProgress })
  return <p>{progress.isError ? 'failed' : 'loading'}</p>
}

test('a 401 from any query clears the cached learner', async () => {
  server.use(http.get('/api/progress', () =>
    HttpResponse.json({ detail: 'Please log in to continue.', code: 'unauthorized' }, { status: 401 })))
  const queryClient = createQueryClient({ retry: false })
  queryClient.setQueryData(queryKeys.me, learner)

  render(
    <QueryClientProvider client={queryClient}>
      <Progress />
    </QueryClientProvider>,
  )

  expect(await screen.findByText('failed')).toBeInTheDocument()
  expect(queryClient.getQueryData(queryKeys.me)).toBeNull()
})
