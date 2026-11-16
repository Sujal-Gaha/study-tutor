import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Markdown } from './Markdown.tsx'

describe('Markdown component', () => {
  it('renders standard markdown elements', () => {
    render(<Markdown content="**bold** and *italic*" />)
    expect(screen.getByText('bold').tagName).toBe('STRONG')
    expect(screen.getByText('italic').tagName).toBe('EM')
  })

  it('unwraps paragraph tags when inline={true}', () => {
    render(
      <span data-testid="parent">
        <Markdown content="Just a simple text" inline />
      </span>,
    )
    const parent = screen.getByTestId('parent')
    expect(parent.querySelector('p')).toBeNull()
    expect(parent.querySelector('.inline-markdown')).not.toBeNull()
    expect(screen.getByText('Just a simple text')).toBeInTheDocument()
  })

  it('renders inline math with KaTeX', () => {
    const { container } = render(<Markdown content="Slope is $m = \frac{\Delta y}{\Delta x}$." inline />)
    const katex = container.querySelector('.katex')
    expect(katex).not.toBeNull()
  })

  it('renders display math with KaTeX', () => {
    const { container } = render(
      <Markdown content={'Formula:\n\n$$\\int_0^1 x^2 dx = \\frac{1}{3}$$'} />,
    )
    expect(container.querySelector('.katex')).not.toBeNull()
  })

  it('gracefully renders malformed LaTeX without throwing an error', () => {
    expect(() => {
      render(<Markdown content="Broken math: $\frac{unclosed$" />)
    }).not.toThrow()
  })

  it('disallows rendering images for security', () => {
    const { container } = render(<Markdown content="![alt](https://example.com/tracking.png)" />)
    expect(container.querySelector('img')).toBeNull()
  })
})
