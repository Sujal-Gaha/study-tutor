import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api } from '../../api/client.ts'
import type { DocumentOut } from '../../api/types.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog.tsx'
import { focusWasDropped } from '../../lib/focus.ts'
import { formatDate } from '../../lib/format.ts'

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function DocumentsPage() {
  const queryClient = useQueryClient()
  const fileInput = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [pendingDelete, setPendingDelete] = useState<DocumentOut | null>(null)
  const listHeading = useRef<HTMLHeadingElement>(null)
  const documents = useQuery({ queryKey: queryKeys.documents, queryFn: api.listDocuments })
  const refresh = () => queryClient.invalidateQueries({ queryKey: queryKeys.documents })
  const retryButton = useRef<HTMLButtonElement>(null)
  // Try again unmounts with the alert, so focus would drop to <body>; only a retry moves focus.
  const focusAfterRetry = useRef(false)
  useEffect(() => {
    if (!focusAfterRetry.current || documents.isPending) return
    focusAfterRetry.current = false
    if (focusWasDropped()) (documents.isError ? retryButton : listHeading).current?.focus()
  }, [documents.isPending, documents.isError, documents.errorUpdatedAt])

  const upload = useMutation({
    mutationFn: (selected: File) => api.uploadDocument(selected),
    onSuccess: async () => {
      setFile(null)
      if (fileInput.current) fileInput.current.value = ''
      await refresh()
    },
  })
  const remove = useMutation({
    mutationFn: (documentId: string) => api.deleteDocument(documentId),
    onSuccess: async () => {
      setPendingDelete(null)
      await refresh()
      // The Delete button that opened the dialog is gone with its row, so focus would fall to the page.
      listHeading.current?.focus()
    },
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (file) upload.mutate(file)
  }

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-2xl font-semibold">Study material</h1>
        <p className="mt-1 text-muted-foreground">
          Upload notes or readings. New lessons and quizzes will draw on them and cite the parts they used.
        </p>
      </div>

      <form onSubmit={onSubmit} className="flex flex-col gap-3 rounded-lg border border-border bg-card p-5">
        <label htmlFor="document-file" className="text-sm font-medium">Choose a file</label>
        <input
          id="document-file"
          ref={fileInput}
          type="file"
          accept=".pdf,.md,.txt"
          aria-describedby={upload.isError ? 'document-file-hint document-file-error' : 'document-file-hint'}
          aria-invalid={upload.isError || undefined}
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className="min-h-11 max-w-full text-sm"
        />
        {/* The size limit is server configuration; a file over it is refused with the real number. */}
        <p id="document-file-hint" className="text-xs text-muted-foreground">PDF, Markdown or plain text.</p>
        {upload.isError && (
          <div id="document-file-error">
            <Alert tone="error">{upload.error.message}</Alert>
          </div>
        )}
        <div>
          <Button type="submit" disabled={!file} loading={upload.isPending} loadingLabel="Uploading…">Upload</Button>
        </div>
      </form>

      <section aria-labelledby="documents-heading" className="flex flex-col gap-3">
        <h2
          id="documents-heading"
          ref={listHeading}
          tabIndex={-1}
          className="text-lg font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          Your documents
        </h2>
        {documents.isPending && <p className="text-muted-foreground">Loading your study material…</p>}
        {documents.isError && (
          <Alert
            tone="error"
            title="Could not load your study material"
            action={
              <Button
                ref={retryButton}
                variant="secondary"
                onClick={() => {
                  focusAfterRetry.current = true
                  void documents.refetch()
                }}
              >
                Try again
              </Button>
            }
          >
            {documents.error.message}
          </Alert>
        )}
        {documents.data?.length === 0 && (
          <p className="text-muted-foreground">No study material yet. Upload a file above to add your first document.</p>
        )}
        {documents.data && documents.data.length > 0 && (
          <ul aria-label="Your documents" className="flex flex-col gap-2">
            {documents.data.map((doc) => (
              <li key={doc.id} className="flex items-center justify-between gap-4 rounded-md border border-border bg-card p-4">
                <div className="min-w-0">
                  <p className="font-medium wrap-anywhere">{doc.filename}</p>
                  <p className="text-xs text-muted-foreground">
                    {`${formatSize(doc.size_bytes)} · ${doc.chunk_count} sections · added ${formatDate(doc.created_at)}`}
                  </p>
                </div>
                <Button
                  variant="secondary"
                  aria-label={`Delete ${doc.filename}`}
                  onClick={() => setPendingDelete(doc)}
                  className="shrink-0"
                >
                  Delete
                </Button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <ConfirmDialog
        open={pendingDelete !== null}
        title={`Delete ${pendingDelete?.filename ?? 'document'}?`}
        confirmLabel="Yes, delete"
        pendingLabel="Deleting…"
        pending={remove.isPending}
        onConfirm={() => pendingDelete && remove.mutate(pendingDelete.id)}
        onCancel={() => setPendingDelete(null)}
      >
        <p>Future lessons will no longer use this document.</p>
        {remove.isError && <Alert tone="error">{remove.error.message}</Alert>}
      </ConfirmDialog>
    </div>
  )
}
