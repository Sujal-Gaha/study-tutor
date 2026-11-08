import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import type { DocumentOut } from '../../api/types.ts'
import { renderApp } from '../../test/render.tsx'
import { server } from '../../test/server.ts'

const notes: DocumentOut = {
  id: 'D1', filename: 'notes.md', size_bytes: 2048, chunk_count: 3, created_at: '2026-11-06T12:00:00+00:00',
}

test('lists, uploads and deletes study material', async () => {
  let documents: DocumentOut[] = [notes]
  server.use(
    http.get('/api/documents', () => HttpResponse.json(documents)),
    http.post('/api/documents', ({ request }) => {
      // Node's fetch cannot serialise jsdom's FormData/File, so the body is not parsed here; real
      // browsers send the file normally. The test checks that a multipart request was made.
      expect(request.headers.get('content-type')).toMatch(/^multipart\/form-data/)
      const created = { ...notes, id: 'D2', filename: 'loops.md' }
      documents = [created, ...documents]
      return HttpResponse.json(created, { status: 201 })
    }),
    http.delete('/api/documents/D1', () => {
      documents = documents.filter((d) => d.id !== 'D1')
      return new HttpResponse(null, { status: 204 })
    }),
  )
  const { user } = renderApp('/documents')

  const list = await screen.findByRole('list', { name: 'Your documents' })
  expect(within(list).getByText('notes.md')).toBeInTheDocument()
  expect(within(list).getByText('2 KB · 3 sections · added Nov 6, 2026')).toBeInTheDocument()

  await user.upload(screen.getByLabelText('Choose a file'), new File(['# Loops'], 'loops.md', { type: 'text/markdown' }))
  await user.click(screen.getByRole('button', { name: 'Upload' }))
  expect(await within(list).findByText('loops.md')).toBeInTheDocument()

  await user.click(within(list).getByRole('button', { name: 'Delete notes.md' }))
  await user.click(screen.getByRole('button', { name: 'Yes, delete' }))
  await expect.poll(() => within(list).queryByText('notes.md')).toBeNull()
})

test('shows upload errors from the API', async () => {
  server.use(
    http.get('/api/documents', () => HttpResponse.json([])),
    http.post('/api/documents', () => HttpResponse.json(
      { detail: 'Unsupported file type. Upload a .pdf, .md or .txt file.', code: 'invalid_input' }, { status: 422 },
    )),
  )
  const { user } = renderApp('/documents')

  expect(await screen.findByText(/No study material yet/)).toBeInTheDocument()
  await user.upload(screen.getByLabelText('Choose a file'), new File(['x'], 'notes.txt', { type: 'text/plain' }))
  await user.click(screen.getByRole('button', { name: 'Upload' }))

  expect(await screen.findByRole('alert')).toHaveTextContent('Unsupported file type')
})
