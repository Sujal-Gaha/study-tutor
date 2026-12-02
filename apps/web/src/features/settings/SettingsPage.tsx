import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../../api/client.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { Alert } from '../../components/ui/Alert.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog.tsx'
import { TextField } from '../../components/ui/TextField.tsx'

type Dialog = 'reset' | 'restart' | 'delete' | null

export function SettingsPage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [dialog, setDialog] = useState<Dialog>(null)
  const [password, setPassword] = useState('')
  const [notice, setNotice] = useState<string | null>(null)

  const reset = useMutation({
    mutationFn: (scope: 'progress' | 'all') => api.resetProgress(scope),
    onSuccess: async (_, scope) => {
      setDialog(null)
      await queryClient.invalidateQueries()
      if (scope === 'all') void navigate('/onboarding', { replace: true })
      else setNotice('Your progress has been reset.')
    },
  })

  const remove = useMutation({
    mutationFn: () => api.deleteAccount(password),
    onSuccess: () => {
      queryClient.clear()
      queryClient.setQueryData(queryKeys.me, null)
      void navigate('/login', { replace: true })
    },
  })

  function close() {
    setDialog(null)
    setPassword('')
    reset.reset()
    remove.reset()
  }

  return (
    <div className="flex flex-col gap-8">
      <h1 className="text-2xl font-semibold">Settings</h1>
      {notice && <Alert tone="success">{notice}</Alert>}

      <section className="flex flex-col gap-2 rounded-lg border border-border bg-card p-5">
        <h2 className="font-semibold">Reset progress</h2>
        <p className="text-sm text-muted-foreground">Clears scores, misconceptions, review dates and sessions. Your syllabus stays.</p>
        <div><Button variant="secondary" onClick={() => setDialog('reset')}>Reset progress</Button></div>
      </section>

      <section className="flex flex-col gap-2 rounded-lg border border-border bg-card p-5">
        <h2 className="font-semibold">Start over</h2>
        <p className="text-sm text-muted-foreground">Removes your progress and your syllabus so you can pick a new subject.</p>
        <div><Button variant="secondary" onClick={() => setDialog('restart')}>Start over</Button></div>
      </section>

      <section className="flex flex-col gap-2 rounded-lg border border-destructive/30 bg-card p-5">
        <h2 className="font-semibold text-red-800 dark:text-red-300">Delete account</h2>
        <p className="text-sm text-muted-foreground">Permanently deletes your account and everything the tutor stored about you.</p>
        <div><Button variant="danger" onClick={() => setDialog('delete')}>Delete account</Button></div>
      </section>

      <ConfirmDialog
        open={dialog === 'reset'}
        title="Reset all progress?"
        confirmLabel="Yes, reset"
        pendingLabel="Resetting progress…"
        pending={reset.isPending}
        onConfirm={() => reset.mutate('progress')}
        onCancel={close}
      >
        <p>This clears your scores and review schedule. It cannot be undone.</p>
        {reset.isError && <Alert tone="error">{reset.error.message}</Alert>}
      </ConfirmDialog>

      <ConfirmDialog
        open={dialog === 'restart'}
        title="Start over with a new subject?"
        confirmLabel="Yes, start over"
        pendingLabel="Starting over…"
        pending={reset.isPending}
        onConfirm={() => reset.mutate('all')}
        onCancel={close}
      >
        <p>Your syllabus and all progress will be removed. It cannot be undone.</p>
        {reset.isError && <Alert tone="error">{reset.error.message}</Alert>}
      </ConfirmDialog>

      <ConfirmDialog
        open={dialog === 'delete'}
        title="Delete your account?"
        confirmLabel="Delete forever"
        pendingLabel="Deleting your account…"
        pending={remove.isPending}
        confirmDisabled={password.length === 0}
        onConfirm={() => remove.mutate()}
        onCancel={close}
      >
        <p>Enter your password to confirm. This cannot be undone.</p>
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={remove.isError ? remove.error.message : null}
        />
      </ConfirmDialog>
    </div>
  )
}
