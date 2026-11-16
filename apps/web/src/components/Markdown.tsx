import type { ComponentProps } from 'react'
import ReactMarkdown from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'

interface MarkdownProps {
  content: string
  inline?: boolean
  className?: string
  disallowedElements?: ComponentProps<typeof ReactMarkdown>['disallowedElements']
}

function isDelimiterRow(line: string): boolean {
  const trimmed = line.trim()
  if (!trimmed) return false
  return /^[|:\-\s]+$/.test(trimmed) && trimmed.includes('-')
}

function isTableHeaderCandidate(line: string): boolean {
  const trimmed = line.trim()
  return trimmed.includes('|') && !isDelimiterRow(line)
}

function normalizeMarkdownTables(text: string): string {
  // GFM tables cannot interrupt a paragraph without an empty line preceding the header row.
  const lines = text.split(/\r?\n/)
  const result: string[] = []

  for (let i = 0; i < lines.length; i++) {
    const current = lines[i]
    const next = lines[i + 1]
    const afterNext = lines[i + 2]

    result.push(current)

    if (
      current.trim().length > 0 &&
      next !== undefined &&
      isTableHeaderCandidate(next) &&
      afterNext !== undefined &&
      isDelimiterRow(afterNext) &&
      !isDelimiterRow(current) &&
      !current.trim().startsWith('|')
    ) {
      result.push('')
    }
  }

  return result.join('\n')
}

export function Markdown({ content, inline = false, className = '', disallowedElements = ['img'] }: MarkdownProps) {
  const normalizedContent = normalizeMarkdownTables(content)

  if (inline) {
    return (
      <span className={`inline-markdown ${className}`}>
        <ReactMarkdown
          remarkPlugins={[remarkGfm, remarkMath]}
          rehypePlugins={[[rehypeKatex, { throwOnError: false }]]}
          disallowedElements={disallowedElements}
          components={{
            p: ({ children }) => <>{children}</>,
          }}
        >
          {normalizedContent}
        </ReactMarkdown>
      </span>
    )
  }

  return (
    <div className={`markdown-content ${className}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false }]]}
        disallowedElements={disallowedElements}
        components={{
          table: ({ node: _node, ...props }) => (
            <div className="my-3 overflow-x-auto">
              <table {...props} />
            </div>
          ),
        }}
      >
        {normalizedContent}
      </ReactMarkdown>
    </div>
  )
}
