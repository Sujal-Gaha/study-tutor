import { useEffect, useRef } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router'
import { Alert } from '../components/ui/Alert.tsx'
import { Button } from '../components/ui/Button.tsx'
import { useMe } from './useMe.ts'

export function RequireAuth() {
  const me = useMe()
  const location = useLocation()
  // Try again leaves with the error, so focus would fall to the page; the first load leaves focus alone.
  const focusAfterRetry = useRef(false)
  useEffect(() => {
    if (!me.isSuccess || !focusAfterRetry.current) return
    // After a redirect to onboarding the main region appears one render later.
    const main = document.getElementById('main')
    if (!main) return
    focusAfterRetry.current = false
    main.focus()
  }, [me.isSuccess, location.pathname])

  if (me.isPending) return <p className="p-8 text-slate-600">Loading your account…</p>
  if (me.isError) {
    return (
      <div className="mx-auto max-w-md p-8">
        <Alert
          tone="error"
          title="Could not load your account"
          action={
            <Button
              variant="secondary"
              onClick={() => {
                focusAfterRetry.current = true
                void me.refetch()
              }}
            >
              Try again
            </Button>
          }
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
