import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useReducer, useRef } from 'react'
import { api } from '../../api/client.ts'
import { ApiError } from '../../api/http.ts'
import { advanceSession } from '../../api/sse.ts'
import type { AdvanceCommand } from '../../api/types.ts'
import { queryKeys } from '../../app/queryKeys.ts'
import { initialStudyState, studyReducer, type UiError } from './studyReducer.ts'

function toUiError(error: unknown): UiError {
  if (error instanceof ApiError) return { code: error.code, message: error.message }
  return { code: 'unknown', message: 'Something went wrong. Please try again.' }
}

export function useStudySession(sessionId: string) {
  const [state, dispatch] = useReducer(studyReducer, initialStudyState)
  const queryClient = useQueryClient()
  const busy = useRef(false)
  const autoStarted = useRef(false)
  const snapshot = useQuery({
    queryKey: queryKeys.session(sessionId),
    queryFn: () => api.getSession(sessionId),
    staleTime: Infinity,
    // Dropped on unmount so every visit reads a fresh snapshot; a cached needs_start would re-send start.
    gcTime: 0,
  })

  useEffect(() => {
    if (snapshot.data) dispatch({ type: 'snapshot', view: snapshot.data })
  }, [snapshot.data])

  const send = useCallback(
    async (command: AdvanceCommand) => {
      if (busy.current) return
      busy.current = true
      dispatch({ type: 'request' })
      try {
        for await (const event of advanceSession(sessionId, command)) dispatch({ type: 'event', event })
      } catch (error) {
        dispatch({ type: 'failed', error: toUiError(error) })
      } finally {
        busy.current = false
        dispatch({ type: 'settled' })
        void queryClient.invalidateQueries({ queryKey: queryKeys.progress })
      }
    },
    [sessionId, queryClient],
  )

  // Requests are deliberately not aborted on unmount: StrictMode remounts would otherwise cancel the
  // first start and race a second one into a 409.
  useEffect(() => {
    if (snapshot.data?.needs_start && !autoStarted.current) {
      autoStarted.current = true
      void send({ kind: 'start' })
    }
  }, [snapshot.data, send])

  const { refetch } = snapshot
  const retry = useCallback(async () => {
    const result = await refetch()
    // A failed refetch still carries the previous data, which can be the pre-start snapshot: applying it
    // would wipe the lesson and send start to a session that already started.
    if (result.isError) {
      dispatch({ type: 'failed', error: toUiError(result.error) })
      return
    }
    if (!result.data) return
    dispatch({ type: 'snapshot', view: result.data })
    if (result.data.needs_start) await send({ kind: 'start' })
  }, [refetch, send])

  return {
    state,
    // A failed refetch keeps the old data; that is reported through state.error so the lesson stays on screen.
    snapshotError: snapshot.data ? null : snapshot.error,
    snapshotPending: snapshot.isPending,
    send,
    retry,
  }
}
