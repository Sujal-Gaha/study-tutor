import { Markdown } from '../../components/Markdown.tsx'
import type { SourceRef } from '../../api/types.ts'

interface LessonViewProps {
  lesson: string
  streaming: boolean
  sources: SourceRef[]
}

export function LessonView({ lesson, streaming, sources }: LessonViewProps) {
  if (!lesson && !streaming) return null
  return (
    <article aria-busy={streaming} className="rounded-lg border border-border bg-card p-6">
      <h2 className="sr-only">Lesson</h2>
      <div className="lesson text-foreground">
        {/* Images would make the browser fetch URLs chosen by the model. */}
        <Markdown content={lesson} />
      </div>
      {streaming && <p role="status" className="mt-3 text-sm text-muted-foreground">Writing your lesson…</p>}
      {sources.length > 0 && (
        <div className="mt-4 border-t border-border pt-3 text-xs text-muted-foreground wrap-anywhere">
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
