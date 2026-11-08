import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { server } from '../test/server.ts'
import { ApiError, apiFetch, isUnauthorized } from './http.ts'

test('returns parsed JSON', async () => {
  await expect(apiFetch('/api/health')).resolves.toEqual({ status: 'ok', model: 'qwen3:4b' })
})

test('turns the error envelope into an ApiError', async () => {
  server.use(http.get('/api/profile', () =>
    HttpResponse.json({ detail: 'No study profile yet.', code: 'not_found' }, { status: 404 })))

  const error = await apiFetch('/api/profile').catch((e: unknown) => e)

  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ status: 404, code: 'not_found', message: 'No study profile yet.' })
})

test('falls back to a generic message for non-JSON errors', async () => {
  server.use(http.get('/api/progress', () => new HttpResponse('Bad gateway', { status: 502 })))

  await expect(apiFetch('/api/progress')).rejects.toMatchObject({
    status: 502, message: 'Something went wrong. Please try again.',
  })
})

test('reports network failures clearly', async () => {
  server.use(http.get('/api/progress', () => HttpResponse.error()))

  await expect(apiFetch('/api/progress')).rejects.toMatchObject({ status: 0, code: 'network_error' })
})

test('returns undefined for 204 responses', async () => {
  server.use(http.post('/api/auth/logout', () => new HttpResponse(null, { status: 204 })))
  await expect(apiFetch('/api/auth/logout', { method: 'POST' })).resolves.toBeUndefined()
})

test('isUnauthorized', () => {
  expect(isUnauthorized(new ApiError(401, 'unauthorized', 'x'))).toBe(true)
  expect(isUnauthorized(new ApiError(404, 'not_found', 'x'))).toBe(false)
  expect(isUnauthorized(new Error('x'))).toBe(false)
})

test('rejects with invalid_response when a 2xx body is not JSON', async () => {
  server.use(http.get('/api/progress', () => new HttpResponse('', { status: 200 })))

  await expect(apiFetch('/api/progress')).rejects.toMatchObject({
    status: 200, code: 'invalid_response', message: 'Something went wrong. Please try again.',
  })
})

test('sets a JSON content type for string bodies only', async () => {
  const seen: Record<string, string | null> = {}
  server.use(
    http.post('/api/json', ({ request }) => {
      seen.json = request.headers.get('content-type')
      return HttpResponse.json({})
    }),
    http.post('/api/upload', ({ request }) => {
      seen.form = request.headers.get('content-type')
      return HttpResponse.json({})
    }),
  )

  await apiFetch('/api/json', { method: 'POST', body: JSON.stringify({ a: 1 }) })
  await apiFetch('/api/upload', { method: 'POST', body: new FormData() })

  expect(seen.json).toBe('application/json')
  expect(seen.form).toMatch(/^multipart\/form-data/)
})
