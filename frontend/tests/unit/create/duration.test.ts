import { describe, expect, it } from 'vitest'
import { clampDuration, DURATION_PRESETS, slidesForDuration } from '@/lib/duration'

describe('duration', () => {
  it('turns minutes into slide counts, keeping room for a table of contents', () => {
    expect(DURATION_PRESETS.map((m) => slidesForDuration(m, false))).toEqual([5, 10, 16, 31, 47, 63])
    expect(slidesForDuration('', true)).toBeNull()
    expect(slidesForDuration('1', false)).toBe(1)
    expect(slidesForDuration('2', true)).toBe(3)
  })
  it('cleans a custom duration', () => {
    expect(['0', '007', '500', '1h30', 'abc'].map(clampDuration)).toEqual(['', '7', '95', '95', ''])
  })
})
