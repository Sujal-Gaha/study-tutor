import { http, HttpResponse } from 'msw'
import { learner } from './fixtures.ts'

export const defaultHandlers = [
  http.get('/api/health', () => HttpResponse.json({ status: 'ok', model: 'qwen3:4b' })),
  http.get('/api/auth/me', () => HttpResponse.json(learner)),
]
