import { useEffect, useRef } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router'
import { Alert } from '../components/ui/Alert.tsx'
import { Button } from '../components/ui/Button.tsx'
import { focusRegion, focusWasDropped } from '../lib/focus.ts'
import { useMe } from './useMe.ts'

export function RequireAuth() {
  const me = useMe()
  const location = useLocation()
  const retryButton = useRef<HTMLButtonElement>(null)
  // Try again unmounts with the alert, so focus would drop to <body>; only a retry moves focus.
  const focusAfterRetry = useRef(false)
  useEffect(() => {
    if (!focusAfterRetry.current || me.isPending) return
    if (me.isError) {
      focusAfterRetry.current = false
      if (focusWasDropped()) retryButton.current?.focus()
      return
    }
    // After a redirect to onboarding the main region appears one render later.
    const main = document.getElementById('main')
    if (!main) return
    focusAfterRetry.current = false
    if (focusWasDropped()) focusRegion(main)
  }, [me.isPending, me.isError, me.errorUpdatedAt, location.pathname])

  if (me.isPending) return <p className="p-8 text-muted-foreground">Loading your account…</p>
  if (me.isError) {
    return (
      <div className="mx-auto max-w-md p-8">
        <Alert
          tone="error"
          title="Could not load your account"
          action={
            <Button
              ref={retryButton}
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
