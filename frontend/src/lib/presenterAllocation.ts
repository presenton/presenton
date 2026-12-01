import { MAX_OUTLINE_SLIDES } from '@/api/outlines'
import { presenterLayoutCount } from './presenterLayouts'

/**
 * Presenter videos on an imported deck: which designed layouts are inserted as new slides, how many videos are left for
 * a corner of the deck's own slides, and where each new slide goes.
 */

export interface PresenterLayoutRef {
  id: string
  archetype?: string | null
}

export interface PresenterInsert {
  layout_id: string
  /** How many of the deck's own slides come before it (0: first). */
  after: number
}

/** A slide with this many words or fewer reads as a section break. */
const BREAK_WORDS = 6

/**
 * `n` is the video count asked for (null: automatic, 0: none), `kept` the presenter layouts the design kept.
 * `corners` is what the import is asked to place on the deck's own slides (null: let it choose).
 * `everySlide` ("All"): each of the deck's own slides gets one, and the inserted slides come on top.
 */
export function allocatePresenters(n: number | null, slideCount: number, kept: PresenterLayoutRef[], everySlide = false): { take: PresenterLayoutRef[]; corners: number | null } {
  if (n === 0) return { take: [], corners: 0 }
  const room = Math.max(0, MAX_OUTLINE_SLIDES - slideCount)
  const wanted = n ?? presenterLayoutCount(slideCount)
  const take = kept.slice(0, Math.min(wanted, room))
  if (n === null) return { take, corners: take.length ? 0 : null }
  return { take, corners: everySlide ? slideCount : Math.min(n - take.length, slideCount) }
}

/**
 * The deck's own slides (0-based) that a title or closing presenter slide will stand next to: corner presenters are
 * better placed elsewhere, so the presenter doesn't show on two slides in a row.
 */
export function neighboursOfInserts(layouts: PresenterLayoutRef[], slideCount: number): number[] {
  const near = new Set<number>()
  for (const { archetype } of layouts) {
    if (archetype === 'title') [0, 1].forEach((i) => near.add(i))
    if (archetype === 'closing') near.add(slideCount - 1)
  }
  return [...near].filter((i) => i >= 0 && i < slideCount).sort((a, b) => a - b)
}

/** All the text on a slide's UI, whatever holds it. */
export function uiWords(ui: unknown): string {
  if (Array.isArray(ui)) return ui.map(uiWords).filter(Boolean).join(' ')
  if (!ui || typeof ui !== 'object') return ''
  return Object.entries(ui)
    .map(([key, value]) => (key === 'text' && typeof value === 'string' ? value : typeof value === 'object' ? uiWords(value) : ''))
    .filter(Boolean)
    .join(' ')
}

/** `slideTexts` is the text of each of the deck's own slides, in order. */
export function placeInserts(layouts: PresenterLayoutRef[], slideTexts: string[]): PresenterInsert[] {
  const count = slideTexts.length
  const words = (text: string) => text.split(/\s+/).filter(Boolean).length
  // Neither the cover nor the last slide is a section break.
  const breaks = slideTexts.flatMap((text, i) => (i > 0 && i < count - 1 && words(text) > 0 && words(text) <= BREAK_WORDS ? [i + 1] : []))
  const after = new Map<number, number>()
  const spread: number[] = []
  layouts.forEach((layout, i) => {
    if (layout.archetype === 'title') after.set(i, Math.min(1, count))
    else if (layout.archetype === 'closing') after.set(i, count)
    else if (layout.archetype === 'section' && breaks.length) after.set(i, breaks.shift()!)
    else spread.push(i)
  })
  spread.forEach((index, k) => {
    const at = Math.round(((k + 1) * count) / (spread.length + 1))
    after.set(index, Math.min(count, Math.max(1, at)))
  })
  return layouts.map((layout, i) => ({ layout_id: layout.id, after: after.get(i)! })).sort((a, b) => a.after - b.after)
}
