import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { ConfirmDialog } from './ConfirmDialog.tsx'

test('renders content only while open and wires the buttons', async () => {
  const onConfirm = vi.fn()
  const onCancel = vi.fn()
  const { rerender } = render(
    <ConfirmDialog open={false} title="Reset?" confirmLabel="Reset" onConfirm={onConfirm} onCancel={onCancel}>
      This cannot be undone.
    </ConfirmDialog>,
  )
  expect(screen.queryByText('This cannot be undone.')).not.toBeInTheDocument()

  rerender(
    <ConfirmDialog open title="Reset?" confirmLabel="Reset" onConfirm={onConfirm} onCancel={onCancel}>
      This cannot be undone.
    </ConfirmDialog>,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Reset' }))
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))

  expect(onConfirm).toHaveBeenCalledOnce()
  expect(onCancel).toHaveBeenCalledOnce()
})

test('Escape cancels unless the action is pending', () => {
  const onCancel = vi.fn()
  const { rerender } = render(
    <ConfirmDialog open title="Reset?" confirmLabel="Reset" onConfirm={vi.fn()} onCancel={onCancel}>
      Body
    </ConfirmDialog>,
  )
  const dialog = screen.getByRole('dialog', { name: 'Reset?' })

  const first = new Event('cancel', { cancelable: true })
  fireEvent(dialog, first)
  expect(onCancel).toHaveBeenCalledOnce()
  expect(first.defaultPrevented).toBe(true)

  rerender(
    <ConfirmDialog open pending title="Reset?" confirmLabel="Reset" onConfirm={vi.fn()} onCancel={onCancel}>
      Body
    </ConfirmDialog>,
  )
  const second = new Event('cancel', { cancelable: true })
  fireEvent(dialog, second)
  expect(onCancel).toHaveBeenCalledOnce()
  expect(second.defaultPrevented).toBe(true)
})
