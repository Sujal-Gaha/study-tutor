export const queryKeys = {
  me: ['me'] as const,
  health: ['health'] as const,
  profile: ['profile'] as const,
  documents: ['documents'] as const,
  progress: ['progress'] as const,
  session: (sessionId: string) => ['session', sessionId] as const,
}
