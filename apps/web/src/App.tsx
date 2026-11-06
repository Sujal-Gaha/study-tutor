import { useQuery } from '@tanstack/react-query'
import { getHealth } from './api/client.ts'

function App() {
  const health = useQuery({ queryKey: ['health'], queryFn: getHealth })

  return (
    <main className="mx-auto flex min-h-svh max-w-2xl flex-col gap-4 px-4 py-12">
      <h1 className="text-3xl font-semibold text-slate-900">Study Tutor</h1>
      <p className="text-slate-600">
        {health.isPending && 'Checking API…'}
        {health.isError && 'API unreachable. Is `make dev-api` running?'}
        {health.isSuccess && `API ${health.data.status}, model ${health.data.model}`}
      </p>
    </main>
  )
}

export default App
