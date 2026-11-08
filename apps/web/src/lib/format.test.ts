import { expect, test } from 'vitest'
import { formatDate, formatPercent } from './format.ts'

test('formats percentages and dates', () => {
  expect(formatPercent(0.666)).toBe('67%')
  expect(formatDate('2026-11-07T12:00:00+00:00')).toBe('Nov 7, 2026')
})
