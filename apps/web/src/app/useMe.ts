import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client.ts'
import { isUnauthorized } from '../api/http.ts'
import type { LearnerOut } from '../api/types.ts'
import { queryKeys } from './queryKeys.ts'

async function fetchMe(): Promise<LearnerOut | null> {
  try {
    return await api.me()
  } catch (error) {
    if (isUnauthorized(error)) return null
    throw error
  }
}

export function useMe() {
  return useQuery({ queryKey: queryKeys.me, queryFn: fetchMe, staleTime: 60_000 })
}
