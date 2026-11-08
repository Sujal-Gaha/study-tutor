import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, type RouteObject } from 'react-router'
import { createQueryClient } from '../app/queryClient.ts'
import { routes } from '../app/routes.tsx'

export function renderWithRoutes(routeTree: RouteObject[], route: string) {
  const queryClient = createQueryClient({ retry: false })
  const router = createMemoryRouter(routeTree, { initialEntries: [route] })
  const user = userEvent.setup()
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return { router, queryClient, user }
}

export function renderApp(route: string) {
  return renderWithRoutes(routes, route)
}
