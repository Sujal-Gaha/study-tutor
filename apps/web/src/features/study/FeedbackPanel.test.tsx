import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { correctFeedback, wrongShortFeedback } from '../../test/fixtures.ts'
import { FeedbackPanel } from './FeedbackPanel.tsx'

test('criterion comments read as a parenthetical, with no em dash', () => {
  render(<FeedbackPanel feedback={wrongShortFeedback} />)

  const items = screen.getAllByRole('listitem')
  expect(items[0]).toHaveTextContent('Met: Names a value (Good.)')
  expect(items[1]).toHaveTextContent('Missing: Used later (Missing.)')
  expect(screen.getByRole('region').textContent).not.toContain('\u2014')
})

test('criteria without a comment end at the criterion', () => {
  render(<FeedbackPanel feedback={{ ...wrongShortFeedback, criteria: [{ criterion: 'Used later', met: false, comment: '' }] }} />)

  expect(screen.getByRole('listitem')).toHaveTextContent(/^Missing: Used later$/)
})

test('the result heading takes focus only when asked to', () => {
  const { unmount } = render(<FeedbackPanel feedback={correctFeedback} />)
  expect(screen.getByRole('heading', { name: 'Correct · 100%' })).not.toHaveFocus()
  unmount()

  render(<FeedbackPanel feedback={correctFeedback} focusOnMount />)
  expect(screen.getByRole('heading', { name: 'Correct · 100%' })).toHaveFocus()
})
