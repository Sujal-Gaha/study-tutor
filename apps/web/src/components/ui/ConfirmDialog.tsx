import { useEffect, useId, useRef, type ReactNode } from 'react'
import { Button } from './Button.tsx'

interface ConfirmDialogProps {
  open: boolean
  title: string
  children: ReactNode
  confirmLabel: string
  pendingLabel?: string
  pending?: boolean
  confirmDisabled?: boolean
  onConfirm: () => void
  onCancel: () => void
}

export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  pendingLabel,
  pending = false,
  confirmDisabled = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
  }, [open])

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        if (!pending) onCancel()
      }}
      className="m-auto w-full max-w-md rounded-lg p-6 shadow-xl backdrop:bg-black/50 bg-card text-card-foreground"
    >
      {open && (
        <>
          <h2 id={titleId} className="text-lg font-semibold wrap-anywhere text-foreground">{title}</h2>
          <div className="mt-2 flex flex-col gap-3 text-sm text-foreground/80">{children}</div>
          <div className="mt-6 flex justify-end gap-3">
            <Button variant="secondary" onClick={onCancel} disabled={pending}>Cancel</Button>
            <Button variant="danger" onClick={onConfirm} loading={pending} loadingLabel={pendingLabel} disabled={confirmDisabled}>
              {confirmLabel}
            </Button>
          </div>
        </>
      )}
    </dialog>
  )
}
