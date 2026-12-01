import { afterEach, describe, expect, it, vi } from 'vitest'
import { i18n } from '@/i18n'
import { PHOTO_MAX_BYTES, clampMediaCount, effectiveVideos, isVideoShare, rememberVideoShare, rememberedVideoShare, shareCount, validatePortrait } from '@/components/create/options'
import { importPresenterNote, presenterNote } from '@/components/create/setupSummary'

const file = (type: string, size: number) => {
  const f = new File(['x'], 'p', { type })
  Object.defineProperty(f, 'size', { value: size })
  return f
}

describe('effectiveVideos', () => {
  it('forces none without a photo', () => {
    expect(effectiveVideos('', false)).toBe('0')
    expect(effectiveVideos('3', false)).toBe('0')
  })
  it('keeps the choice with a photo', () => {
    expect(effectiveVideos('3', true)).toBe('3')
    expect(effectiveVideos('', true)).toBe('')
  })
})

describe('validatePortrait', () => {
  it('accepts jpeg/png/webp up to 10 MB', () => {
    expect(validatePortrait(file('image/png', 1_000_000))).toBeNull()
    expect(validatePortrait(file('image/webp', PHOTO_MAX_BYTES))).toBeNull()
  })
  it('rejects other types and oversize files', () => {
    expect(validatePortrait(file('image/gif', 10))).toMatch(/JPEG, PNG or WebP/)
    expect(validatePortrait(file('image/jpeg', PHOTO_MAX_BYTES + 1))).toMatch(/10 MB/)
  })
})

describe('clampMediaCount cap', () => {
  it('caps at max, defaulting to MAX_SLIDES', () => {
    expect(clampMediaCount('9', 4)).toBe('4')
    expect(clampMediaCount('9')).toBe('9')
  })
})

describe('importPresenterNote', () => {
  it('speaks about the imported deck and the slides it adds', () => {
    expect(importPresenterNote(false, '3', 12)).toBeNull()
    expect(importPresenterNote(true, '3', 12)).toMatch(/^3 presenter videos: new slides/)
    // Never more videos than the deck has slides.
    expect(importPresenterNote(true, '20', 12)).toMatch(/^12 presenter videos/)
    expect(importPresenterNote(true, '', 12)).toContain('New presenter slides')
    expect(importPresenterNote(true, '0', 12)).toBe(presenterNote(true, '0'))
  })

  describe('agrees with the count', () => {
    afterEach(() => {
      i18n.global.locale.value = 'en'
    })

    it('in English and Italian', () => {
      expect(importPresenterNote(true, '1', 12)).toMatch(/^1 presenter video:/)
      i18n.global.locale.value = 'it'
      expect(importPresenterNote(true, '1', 12)).toMatch(/^1 video del presentatore:/)
      expect(importPresenterNote(true, '3', 12)).toMatch(/^3 video del presentatore:/)
    })
  })
})

describe('presenter video share', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    localStorage.clear()
  })

  it('tells a share from a count', () => {
    expect(['30%', '50%', '80%', '100%'].every(isVideoShare)).toBe(true)
    expect(['', '0', '30', 'abc', '45%'].some(isVideoShare)).toBe(false)
  })

  it.each([
    ['30%', 16, 5],
    ['50%', 5, 3],
    ['80%', 10, 8],
    ['30%', 1, 1],
    ['100%', 12, 12],
    ['50%', 0, 0],
  ])('%s of %i slides is %i', (share, base, count) => {
    expect(shareCount(share, base)).toBe(count)
  })

  it('remembers a share per deck and ignores anything else', () => {
    rememberVideoShare('a', '50%')
    expect(rememberedVideoShare('a')).toBe('50%')
    expect(rememberedVideoShare('b')).toBeNull()
    localStorage.setItem('slideshows.videoShare.b', 'abc')
    expect(rememberedVideoShare('b')).toBeNull()
  })

  it('survives storage being unavailable', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    expect(() => rememberVideoShare('a', '50%')).not.toThrow()
    expect(rememberedVideoShare('a')).toBeNull()
  })

  it('has its own notes', () => {
    expect(presenterNote(true, '30%')).toBe('About 30% of the slides get a presenter video, counted when the slides are generated')
    expect(presenterNote(true, '100%')).toBe('Every slide except the table of contents gets a presenter video')
    expect(importPresenterNote(true, '30%', 16)).toMatch(/^5 presenter videos/)
    expect(importPresenterNote(true, '100%', 16)).toBe(
      'Every one of your slides gets a presenter, plus new presenter slides in your style. Designing takes a few minutes.',
    )
  })
})
