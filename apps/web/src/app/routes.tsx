import { Navigate, type RouteObject } from 'react-router'
import { LoginPage } from '../features/auth/LoginPage.tsx'
import { RegisterPage } from '../features/auth/RegisterPage.tsx'
import { DashboardPage } from '../features/dashboard/DashboardPage.tsx'
import { DocumentsPage } from '../features/documents/DocumentsPage.tsx'
import { OnboardingPage } from '../features/onboarding/OnboardingPage.tsx'
import { SettingsPage } from '../features/settings/SettingsPage.tsx'
import { StudyPage } from '../features/study/StudyPage.tsx'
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
          { path: '/dashboard', element: <DashboardPage /> },
          { path: '/onboarding', element: <OnboardingPage /> },
          { path: '/study/:sessionId', element: <StudyPage /> },
          { path: '/documents', element: <DocumentsPage /> },
          { path: '/settings', element: <SettingsPage /> },
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]
