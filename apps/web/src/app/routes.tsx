import { Navigate, type RouteObject } from 'react-router'
import { Layout } from './Layout.tsx'
import { NotFoundPage } from './NotFoundPage.tsx'
import { RequireAuth } from './RequireAuth.tsx'

export const routes: RouteObject[] = [
  // Public pages (Task 20 adds /login and /register here).
  {
    element: <RequireAuth />,
    children: [
      {
        element: <Layout />,
        children: [
          { index: true, element: <Navigate to="/dashboard" replace /> },
          // Protected pages (Tasks 21, 22, 23, 25, 29 add theirs here).
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]
