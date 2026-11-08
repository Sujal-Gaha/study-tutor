import { http, HttpResponse } from 'msw'
import { learner, progress } from './fixtures.ts'

export const defaultHandlers = [
  http.get('/api/health', () => HttpResponse.json({ status: 'ok', model: 'qwen3:4b' })),
  http.get('/api/auth/me', () => HttpResponse.json(learner)),
  http.get('/api/progress', () => HttpResponse.json(progress)),
]
