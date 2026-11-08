import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { mcqEvent } from '../../test/fixtures.ts'
import { QuestionCard } from './QuestionCard.tsx'

test('takes focus on mount when asked and nothing else holds it', () => {
  render(<QuestionCard prompt={mcqEvent} disabled={false} focusOnMount onSubmit={vi.fn()} />)

  expect(screen.getByRole('heading', { name: 'Question 1 of 3' })).toHaveFocus()
})

test('leaves focus on an element that already has it', () => {
  const feedbackHeading = document.createElement('h2')
  feedbackHeading.tabIndex = -1
  document.body.append(feedbackHeading)
  try {
    feedbackHeading.focus()

    render(<QuestionCard prompt={mcqEvent} disabled={false} focusOnMount onSubmit={vi.fn()} />)

    expect(feedbackHeading).toHaveFocus()
  } finally {
    feedbackHeading.remove()
  }
})

test('does not take focus unless asked', () => {
  render(<QuestionCard prompt={mcqEvent} disabled={false} onSubmit={vi.fn()} />)

  expect(document.body).toHaveFocus()
})
