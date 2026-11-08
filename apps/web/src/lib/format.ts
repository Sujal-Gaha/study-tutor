const DATE_FORMAT = new Intl.DateTimeFormat('en', { dateStyle: 'medium' })

export function formatDate(iso: string): string {
  return DATE_FORMAT.format(new Date(iso))
}

export function formatPercent(score: number): string {
  return `${Math.round(score * 100)}%`
}
