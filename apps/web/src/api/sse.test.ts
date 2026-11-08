import { http, HttpResponse } from 'msw'
import { expect, test, vi } from 'vitest'
import { mcqEvent } from '../test/fixtures.ts'
import { server } from '../test/server.ts'
import { sseResponse } from '../test/sse.ts'
import { ApiError } from './http.ts'
import { advanceSession, readSse } from './sse.ts'

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder()
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
}

async function collect<T>(iterable: AsyncIterable<T>): Promise<T[]> {
  const items: T[] = []
  for await (const item of iterable) items.push(item)
  return items
}

test('reassembles events split across chunks and ignores comments', async () => {
  const messages = await collect(readSse(streamOf([
    ': keep-alive\n\nda', 'ta: {"a":1}\n', '\nevent: custom\ndata: line1\ndata: line2\r\n\r\n', 'data: tail',
  ])))

  expect(messages).toEqual([
    { event: 'message', data: '{"a":1}' },
    { event: 'custom', data: 'line1\nline2' },
    { event: 'message', data: 'tail' },
  ])
})

test('advanceSession yields typed tutor events', async () => {
  server.use(http.post('/api/sessions/S1/advance', async ({ request }) => {
    expect(await request.json()).toEqual({ kind: 'start' })
    return sseResponse([{ event: 'lesson_delta', text: 'Hi ' }, mcqEvent])
  }))

  const events = await collect(advanceSession('S1', { kind: 'start' }))

  expect(events).toEqual([{ event: 'lesson_delta', text: 'Hi ' }, mcqEvent])
})

test('advanceSession throws ApiError for JSON error responses', async () => {
  server.use(http.post('/api/sessions/S1/advance', () =>
    HttpResponse.json({ detail: 'Already working.', code: 'conflict' }, { status: 409 })))

  const error = await collect(advanceSession('S1', { kind: 'start' })).catch((e: unknown) => e)

  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ status: 409, message: 'Already working.' })
})

test('handles a CRLF split across chunk boundaries', async () => {
  expect(await collect(readSse(streamOf(['data: a\r', '\n\r', '\n'])))).toEqual([
    { event: 'message', data: 'a' },
  ])
  expect(await collect(readSse(streamOf(['data: a\r\n\r', '\ndata: b\r\n\r\n'])))).toEqual([
    { event: 'message', data: 'a' },
    { event: 'message', data: 'b' },
  ])
})

test('cancels the underlying stream when the consumer stops early', async () => {
  const encoder = new TextEncoder()
  const cancel = vi.fn()
  const endless = new ReadableStream<Uint8Array>({
    pull(controller) {
      controller.enqueue(encoder.encode('data: x\n\n'))
    },
    cancel,
  })

  for await (const message of readSse(endless)) {
    expect(message.data).toBe('x')
    break
  }

  expect(cancel).toHaveBeenCalledTimes(1)
})

test('advanceSession rejects with ApiError for a malformed data payload', async () => {
  server.use(http.post('/api/sessions/S1/advance', () =>
    new HttpResponse('data: {not json\n\n', { headers: { 'Content-Type': 'text/event-stream' } })))

  const error = await collect(advanceSession('S1', { kind: 'start' })).catch((e: unknown) => e)

  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ code: 'invalid_response' })
})

test('advanceSession ends quietly when aborted mid-stream', async () => {
  const controller = new AbortController()
  server.use(http.post('/api/sessions/S1/advance', () => {
    const encoder = new TextEncoder()
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(encoder.encode(`data: ${JSON.stringify({ event: 'lesson_delta', text: 'Hi ' })}\n\n`))
      },
    })
    return new HttpResponse(body, { headers: { 'Content-Type': 'text/event-stream' } })
  }))

  const events: unknown[] = []
  for await (const event of advanceSession('S1', { kind: 'start' }, controller.signal)) {
    events.push(event)
    controller.abort()
  }

  expect(events).toEqual([{ event: 'lesson_delta', text: 'Hi ' }])
})
