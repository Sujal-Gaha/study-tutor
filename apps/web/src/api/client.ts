import { apiFetch } from './http.ts'
import type {
  DocumentOut,
  HealthResponse,
  LearnerOut,
  ProfileOut,
  ProgressOut,
  SessionStartOut,
  SessionView,
} from './types.ts'

const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) })

export const api = {
  health: () => apiFetch<HealthResponse>('/api/health'),
  me: () => apiFetch<LearnerOut>('/api/auth/me'),
  register: (username: string, password: string) =>
    apiFetch<LearnerOut>('/api/auth/register', { method: 'POST', ...json({ username, password }) }),
  login: (username: string, password: string) =>
    apiFetch<LearnerOut>('/api/auth/login', { method: 'POST', ...json({ username, password }) }),
  logout: () => apiFetch<void>('/api/auth/logout', { method: 'POST' }),
  getProfile: () => apiFetch<ProfileOut>('/api/profile'),
  createProfile: (subject: string, goals: string) =>
    apiFetch<ProfileOut>('/api/profile', { method: 'PUT', ...json({ subject, goals }) }),
  getProgress: () => apiFetch<ProgressOut>('/api/progress'),
  resetProgress: (scope: 'progress' | 'all') =>
    apiFetch<void>(`/api/progress?scope=${scope}`, { method: 'DELETE' }),
  deleteAccount: (password: string) => apiFetch<void>('/api/account', { method: 'DELETE', ...json({ password }) }),
  listDocuments: () => apiFetch<DocumentOut[]>('/api/documents'),
  uploadDocument: (file: File) => {
    const body = new FormData()
    body.append('file', file)
    return apiFetch<DocumentOut>('/api/documents', { method: 'POST', body })
  },
  deleteDocument: (documentId: string) =>
    apiFetch<void>(`/api/documents/${encodeURIComponent(documentId)}`, { method: 'DELETE' }),
  startSession: () => apiFetch<SessionStartOut>('/api/sessions', { method: 'POST' }),
  getSession: (sessionId: string) => apiFetch<SessionView>(`/api/sessions/${encodeURIComponent(sessionId)}`),
}
