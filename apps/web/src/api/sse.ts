import { ApiError, apiUrl, networkError, toApiError } from './http.ts'
import type { AdvanceCommand, TutorEvent } from './types.ts'

export interface SseMessage {
  event: string
  data: string
}

function parseBlock(block: string): SseMessage | null {
  let event = 'message'
  const data: string[] = []
  for (const line of block.split('\n')) {
    if (line === '' || line.startsWith(':')) continue
    const colon = line.indexOf(':')
    const field = colon === -1 ? line : line.slice(0, colon)
    let value = colon === -1 ? '' : line.slice(colon + 1)
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'event') event = value
    else if (field === 'data') data.push(value)
  }
  return data.length > 0 ? { event, data: data.join('\n') } : null
}

export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<SseMessage> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        const message = parseBlock(buffer.slice(0, boundary))
        buffer = buffer.slice(boundary + 2)
        if (message) yield message
        boundary = buffer.indexOf('\n\n')
      }
    }
    const tail = parseBlock(buffer + decoder.decode())
    if (tail) yield tail
  } finally {
    reader.releaseLock()
  }
}

export async function* advanceSession(
  sessionId: string,
  command: AdvanceCommand,
  signal?: AbortSignal,
): AsyncGenerator<TutorEvent> {
  let response: Response
  try {
    response = await fetch(apiUrl(`/api/sessions/${encodeURIComponent(sessionId)}/advance`), {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify(command),
      signal,
    })
  } catch {
    if (signal?.aborted) return
    throw networkError()
  }
  if (!response.ok) throw await toApiError(response)
  if (!response.body) throw new ApiError(0, 'stream_error', 'The tutor response could not be read.')
  for await (const message of readSse(response.body)) {
    yield JSON.parse(message.data) as TutorEvent
  }
}
