import type { ComponentProps } from 'react'
import ReactMarkdown from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkMath from 'remark-math'

interface MarkdownProps {
  content: string
  inline?: boolean
  className?: string
  disallowedElements?: ComponentProps<typeof ReactMarkdown>['disallowedElements']
}

export function Markdown({ content, inline = false, className = '', disallowedElements = ['img'] }: MarkdownProps) {
  if (inline) {
    return (
      <span className={`inline-markdown ${className}`}>
        <ReactMarkdown
          remarkPlugins={[remarkMath]}
          rehypePlugins={[[rehypeKatex, { throwOnError: false }]]}
          disallowedElements={disallowedElements}
          components={{
            p: ({ children }) => <>{children}</>,
          }}
        >
          {content}
        </ReactMarkdown>
      </span>
    )
  }

  return (
    <div className={`markdown-content ${className}`}>
      <ReactMarkdown
        remarkPlugins={[remarkMath]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false }]]}
        disallowedElements={disallowedElements}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}
