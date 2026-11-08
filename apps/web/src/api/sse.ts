import { ApiError, apiUrl, invalidResponse, networkError, toApiError } from './http.ts'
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
  // A trailing CR may be the first half of a CRLF split across chunks, so hold it back.
  let heldCr = false
  let finished = false
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      let text: string = (heldCr ? '\r' : '') + decoder.decode(value, { stream: true })
      heldCr = text.endsWith('\r')
      if (heldCr) text = text.slice(0, -1)
      buffer += text.replace(/\r\n?/g, '\n')
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        const message = parseBlock(buffer.slice(0, boundary))
        buffer = buffer.slice(boundary + 2)
        if (message) yield message
        boundary = buffer.indexOf('\n\n')
      }
    }
    const tail = parseBlock(buffer + decoder.decode() + (heldCr ? '\n' : ''))
    finished = true
    if (tail) yield tail
  } finally {
    // Stopping early (break, abort, error) must close the HTTP connection, not just drop the lock.
    if (!finished) await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}

function parseEvent(data: string): TutorEvent {
  try {
    return JSON.parse(data) as TutorEvent
  } catch {
    throw invalidResponse(0)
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
  try {
    for await (const message of readSse(response.body)) {
      yield parseEvent(message.data)
    }
  } catch (error) {
    if (signal?.aborted) return
    throw error
  }
}
