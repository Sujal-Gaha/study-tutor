import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, NavLink, Outlet, useNavigate } from 'react-router'
import { api } from '../api/client.ts'
import { isUnauthorized } from '../api/http.ts'
import { Alert } from '../components/ui/Alert.tsx'
import { Button } from '../components/ui/Button.tsx'
import { ThemeToggle } from '../components/ThemeToggle.tsx'
import { queryKeys } from './queryKeys.ts'
import { useMe } from './useMe.ts'

const navClass = ({ isActive }: { isActive: boolean }) =>
  `inline-flex min-h-11 items-center rounded-md px-3 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-ring ${isActive ? 'bg-primary/10 text-primary-text' : 'text-muted-foreground hover:text-foreground'}`

export function Layout() {
  const me = useMe()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const health = useQuery({ queryKey: queryKeys.health, queryFn: api.health, staleTime: Infinity })
  const logout = useMutation({
    mutationFn: api.logout,
    onSuccess: leaveSession,
    onError: (error) => {
      if (isUnauthorized(error)) leaveSession()
    },
  })

  function leaveSession() {
    queryClient.clear()
    queryClient.setQueryData(queryKeys.me, null)
    void navigate('/login', { replace: true })
  }

  return (
    <div className="flex min-h-svh flex-col bg-background">
      <header className="border-b border-border bg-card">
        <div className="mx-auto flex max-w-3xl flex-wrap items-center gap-4 px-4 py-3">
          <Link to="/dashboard" className="inline-flex min-h-11 items-center text-lg font-semibold text-foreground">Study Tutor</Link>
          <nav aria-label="Main" className="flex flex-wrap gap-1">
            <NavLink to="/dashboard" className={navClass}>Dashboard</NavLink>
            <NavLink to="/documents" className={navClass}>Study material</NavLink>
            <NavLink to="/settings" className={navClass}>Settings</NavLink>
          </nav>
          <div className="ml-auto flex min-w-0 items-center gap-3">
            <span title={me.data?.username} className="max-w-40 truncate text-sm text-muted-foreground">{me.data?.username}</span>
            <ThemeToggle />
            <Button variant="secondary" onClick={() => logout.mutate()} loading={logout.isPending} loadingLabel="Logging out…">
              Log out
            </Button>
          </div>
        </div>
        {logout.isError && !isUnauthorized(logout.error) && (
          <div className="mx-auto max-w-3xl px-4 pb-3">
            <Alert tone="error">Could not log out. {logout.error.message}</Alert>
          </div>
        )}
      </header>
      {/* RequireAuth focuses this after Try again; the inset ring stays on screen at phone width. */}
      <main
        id="main"
        className="mx-auto w-full max-w-3xl flex-1 px-4 py-8 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring"
      >
        <Outlet />
      </main>
      <footer className="px-4 py-4 text-center text-xs text-muted-foreground wrap-anywhere">
        {health.data ? `Model: ${health.data.model}` : null}
      </footer>
    </div>
  )
}
