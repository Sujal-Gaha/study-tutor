import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { LessonView } from './LessonView.tsx'

test('renders markdown formatting', () => {
  render(<LessonView lesson="A **variable** names a value." streaming={false} sources={[]} />)

  expect(screen.getByText('variable').tagName).toBe('STRONG')
})

test('never renders images, so lesson output cannot trigger external requests', () => {
  const { container } = render(
    <LessonView lesson={'Look: ![tracker](https://attacker.example/pixel.png?q=secret)\n\nAfter.'} streaming={false} sources={[]} />,
  )

  expect(container.querySelector('img')).toBeNull()
  expect(screen.getByText('After.')).toBeInTheDocument()
})

test('renders inline and block mathematical notation using KaTeX', () => {
  const { container } = render(
    <LessonView
      lesson={'Consider model $y = wx + b$ and loss:\n\n$$\n\\frac{\\partial L}{\\partial w} = 2(y - t)x\n$$'}
      streaming={false}
      sources={[]}
    />,
  )

  const katexElements = container.querySelectorAll('.katex')
  expect(katexElements.length).toBeGreaterThanOrEqual(2)
  expect(container.querySelector('.katex-display')).not.toBeNull()
})
