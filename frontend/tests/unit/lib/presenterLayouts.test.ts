import { describe, expect, it } from 'vitest'
import { presenterLayoutCount } from '@/lib/presenterLayouts'

describe('presenterLayoutCount', () => {
  it.each([
    [0, 3],
    [1, 3],
    [5, 3],
    [12, 3],
    [13, 3],
    [14, 3],
    [17, 3],
    [18, 4],
    [22, 4],
    [23, 5],
    [30, 6],
    [45, 9],
    [47, 9],
    [48, 10],
    [100, 10],
  ])('%i slides -> %i layouts', (slides, layouts) => {
    expect(presenterLayoutCount(slides)).toBe(layouts)
  })
})
