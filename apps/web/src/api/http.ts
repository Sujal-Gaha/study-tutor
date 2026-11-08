const GENERIC_MESSAGE = 'Something went wrong. Please try again.'
const NETWORK_MESSAGE = 'Cannot reach the tutor API. Is the server running?'

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

export function isUnauthorized(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401
}

export function invalidResponse(status: number): ApiError {
  return new ApiError(status, 'invalid_response', GENERIC_MESSAGE)
}

export function networkError(): ApiError {
  return new ApiError(0, 'network_error', NETWORK_MESSAGE)
}

/** Absolute URL on the current origin (the Vite dev server proxies /api to the backend). */
export function apiUrl(path: string): string {
  return new URL(path, window.location.origin).toString()
}

export async function toApiError(response: Response): Promise<ApiError> {
  let body: unknown = null
  try {
    body = await response.json()
  } catch {
    // Not JSON (e.g. a proxy error page).
  }
  if (body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string') {
    const code = 'code' in body && typeof body.code === 'string' ? body.code : 'http_error'
    return new ApiError(response.status, code, body.detail)
  }
  return new ApiError(response.status, 'http_error', GENERIC_MESSAGE)
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  // JSON bodies are strings; FormData uploads must let the browser set the multipart boundary.
  if (typeof init.body === 'string' && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  let response: Response
  try {
    response = await fetch(apiUrl(path), { credentials: 'same-origin', ...init, headers })
  } catch {
    throw networkError()
  }
  if (!response.ok) throw await toApiError(response)
  if (response.status === 204) return undefined as T
  try {
    return (await response.json()) as T
  } catch {
    throw invalidResponse(response.status)
  }
}
