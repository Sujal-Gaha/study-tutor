import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { Button } from './Button.tsx'

test('a loading button says it is working instead of relying on colour', () => {
  const { rerender } = render(<Button>Upload</Button>)
  const button = screen.getByRole('button', { name: 'Upload' })
  expect(button).toBeEnabled()
  expect(button).not.toHaveAttribute('aria-busy')

  rerender(<Button loading>Upload</Button>)
  expect(button).toHaveTextContent('Working…')
  expect(button).toBeDisabled()
  expect(button).toHaveAttribute('aria-busy', 'true')

  rerender(<Button loading loadingLabel="Uploading…">Upload</Button>)
  expect(button).toHaveTextContent('Uploading…')
})
