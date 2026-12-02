import { Link } from 'react-router'

export function NotFoundPage() {
  return (
    <main className="mx-auto flex min-h-svh max-w-md flex-col justify-center gap-4 px-4">
      <h1 className="text-2xl font-semibold text-foreground">Page not found</h1>
      <Link to="/dashboard" className="inline-flex min-h-11 items-center self-start text-primary-text underline">Go to your dashboard</Link>
    </main>
  )
}
