import ReactMarkdown from 'react-markdown'
import type { SourceRef } from '../../api/types.ts'

interface LessonViewProps {
  lesson: string
  streaming: boolean
  sources: SourceRef[]
}

export function LessonView({ lesson, streaming, sources }: LessonViewProps) {
  if (!lesson && !streaming) return null
  return (
    <article aria-busy={streaming} className="rounded-lg border border-slate-200 bg-white p-6">
      <h2 className="sr-only">Lesson</h2>
      <div className="lesson text-slate-800">
        {/* Images would make the browser fetch URLs chosen by the model. */}
        <ReactMarkdown disallowedElements={['img']}>{lesson}</ReactMarkdown>
      </div>
      {streaming && <p role="status" className="mt-3 text-sm text-slate-500">Writing your lesson…</p>}
      {sources.length > 0 && (
        <div className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-500 wrap-anywhere">
          <p className="font-medium">Sources</p>
          <ol className="list-decimal pl-5">
            {sources.map((source) => (
              <li key={`${source.document_id}-${source.chunk_index}`}>
                {source.filename} (part {source.chunk_index + 1})
              </li>
            ))}
          </ol>
        </div>
      )}
    </article>
  )
}
