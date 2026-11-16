import { screen, waitFor, within } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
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
  // The row and its Delete button are gone, so focus lands on the list heading instead of the page.
  expect(screen.getByRole('heading', { name: 'Your documents' })).toHaveFocus()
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
  expect(screen.getByLabelText('Choose a file')).toHaveAccessibleDescription(
    'PDF, Markdown or plain text. Unsupported file type. Upload a .pdf, .md or .txt file.',
  )
})

test('an empty list says how to add the first document', async () => {
  server.use(http.get('/api/documents', () => HttpResponse.json([])))
  renderApp('/documents')

  expect(await screen.findByText('No study material yet. Upload a file above to add your first document.')).toBeInTheDocument()
  expect(screen.getByLabelText('Choose a file')).toHaveAccessibleDescription('PDF, Markdown or plain text.')
})

test('a failed load can be retried', async () => {
  let calls = 0
  server.use(http.get('/api/documents', () => {
    calls += 1
    return calls === 1
      ? HttpResponse.json({ detail: 'The server could not list documents.', code: 'internal_error' }, { status: 500 })
      : HttpResponse.json([notes])
  }))
  const { user } = renderApp('/documents')

  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Could not load your study material')
  expect(alert).toHaveTextContent('The server could not list documents.')
  await user.click(within(alert).getByRole('button', { name: 'Try again' }))

  expect(await screen.findByRole('list', { name: 'Your documents' })).toHaveTextContent('notes.md')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  // The Try again button left with the alert, so focus goes to the list heading instead of the page.
  expect(screen.getByRole('heading', { name: 'Your documents' })).toHaveFocus()
})

test('documents loaded with the page leave focus alone', async () => {
  server.use(http.get('/api/documents', () => HttpResponse.json([notes])))
  renderApp('/documents')

  expect(await screen.findByRole('list', { name: 'Your documents' })).toHaveTextContent('notes.md')
  expect(screen.getByRole('heading', { name: 'Your documents' })).not.toHaveFocus()
})

const listDown = () =>
  HttpResponse.json({ detail: 'The server could not list documents.', code: 'internal_error' }, { status: 500 })

test('a retry that fails again puts focus back on try again', async () => {
  server.use(http.get('/api/documents', async () => {
    await delay(20)
    return listDown()
  }))
  const { user } = renderApp('/documents')

  await user.click(await screen.findByRole('button', { name: 'Try again' }))
  // The alert and its button leave while the refetch runs.
  expect(await screen.findByText('Loading your study material…')).toBeInTheDocument()

  await waitFor(() => expect(screen.getByRole('button', { name: 'Try again' })).toHaveFocus())
})

test('an upload after a failed retry refreshes the list without moving focus', async () => {
  let calls = 0
  server.use(
    http.get('/api/documents', () => {
      calls += 1
      return calls <= 2 ? listDown() : HttpResponse.json([notes])
    }),
    http.post('/api/documents', () => HttpResponse.json(notes, { status: 201 })),
  )
  const { user } = renderApp('/documents')

  await user.click(await screen.findByRole('button', { name: 'Try again' }))
  await waitFor(() => expect(calls).toBe(2))
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load your study material')
  await user.upload(screen.getByLabelText('Choose a file'), new File(['# Notes'], 'notes.md', { type: 'text/markdown' }))
  await user.click(screen.getByRole('button', { name: 'Upload' }))

  expect(await screen.findByRole('list', { name: 'Your documents' })).toHaveTextContent('notes.md')
  expect(screen.getByRole('heading', { name: 'Your documents' })).not.toHaveFocus()
})

test('a retry leaves focus where the learner moved it while the list loaded', async () => {
  let calls = 0
  server.use(http.get('/api/documents', async () => {
    calls += 1
    if (calls === 1) return listDown()
    await delay(50)
    return HttpResponse.json([notes])
  }))
  const { user } = renderApp('/documents')

  await user.click(await screen.findByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('Loading your study material…')).toBeInTheDocument()
  const fileInput = screen.getByLabelText('Choose a file')
  fileInput.focus()

  expect(await screen.findByRole('list', { name: 'Your documents' })).toHaveTextContent('notes.md')
  expect(fileInput).toHaveFocus()
})
