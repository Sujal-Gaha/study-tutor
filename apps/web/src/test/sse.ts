import { HttpResponse } from 'msw'
import type { TutorEvent } from '../api/types.ts'

export function sseResponse(events: TutorEvent[]): HttpResponse<string> {
  const body = events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join('')
  return new HttpResponse(body, { headers: { 'Content-Type': 'text/event-stream' } })
}
