import { Navigate, type RouteObject } from 'react-router'
import { LoginPage } from '../features/auth/LoginPage.tsx'
import { RegisterPage } from '../features/auth/RegisterPage.tsx'
import { OnboardingPage } from '../features/onboarding/OnboardingPage.tsx'
import { Layout } from './Layout.tsx'
import { NotFoundPage } from './NotFoundPage.tsx'
import { RequireAuth } from './RequireAuth.tsx'

export const routes: RouteObject[] = [
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <Layout />,
        children: [
          { index: true, element: <Navigate to="/dashboard" replace /> },
          { path: '/onboarding', element: <OnboardingPage /> },
          // Protected pages (Tasks 22, 23, 25, 29 add theirs here).
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]
