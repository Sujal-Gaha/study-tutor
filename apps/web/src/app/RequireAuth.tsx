import { Navigate, Outlet, useLocation } from 'react-router'
import { Alert } from '../components/ui/Alert.tsx'
import { Button } from '../components/ui/Button.tsx'
import { useMe } from './useMe.ts'

export function RequireAuth() {
  const me = useMe()
  const location = useLocation()

  if (me.isPending) return <p className="p-8 text-slate-600">Loading…</p>
  if (me.isError) {
    return (
      <div className="mx-auto max-w-md p-8">
        <Alert
          tone="error"
          title="Could not load your account"
          action={<Button variant="secondary" onClick={() => void me.refetch()}>Try again</Button>}
        >
          {me.error.message}
        </Alert>
      </div>
    )
  }
  if (!me.data) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (!me.data.has_profile && location.pathname !== '/onboarding') return <Navigate to="/onboarding" replace />
  return <Outlet />
}
