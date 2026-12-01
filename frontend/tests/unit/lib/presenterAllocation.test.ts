import { describe, expect, it } from 'vitest'
import { allocatePresenters, neighboursOfInserts, placeInserts, uiWords } from '@/lib/presenterAllocation'

const kept = [
  { id: 't', archetype: 'title' },
  { id: 'c', archetype: 'content' },
  { id: 's', archetype: 'section' },
  { id: 'e', archetype: 'closing' },
]
const ids = (r: { take: { id: string }[] }) => r.take.map((l) => l.id)

describe('allocatePresenters', () => {
  it('a fixed count inserts what the layouts allow and puts the rest in corners', () => {
    expect(allocatePresenters(2, 15, kept)).toMatchObject({ corners: 0 })
    expect(ids(allocatePresenters(2, 15, kept))).toEqual(['t', 'c'])
    expect(allocatePresenters(8, 15, kept).corners).toBe(4)
    expect(ids(allocatePresenters(8, 15, kept))).toEqual(['t', 'c', 's', 'e'])
  })

  it('automatic inserts up to the usual share and adds no corners', () => {
    const r = allocatePresenters(null, 15, kept)
    expect(ids(r)).toEqual(['t', 'c', 's'])
    expect(r.corners).toBe(0)
  })

  it('with no layout kept it falls back to corners only', () => {
    expect(allocatePresenters(null, 15, [])).toEqual({ take: [], corners: null })
    expect(allocatePresenters(3, 15, [])).toEqual({ take: [], corners: 3 })
  })

  it('every slide keeps a corner for all of the deck, with the inserts on top', () => {
    const r = allocatePresenters(10, 10, kept.slice(0, 2), true)
    expect(ids(r)).toEqual(['t', 'c'])
    expect(r.corners).toBe(10)
  })

  it('none asked adds nothing', () => {
    expect(allocatePresenters(0, 15, kept)).toEqual({ take: [], corners: 0 })
  })

  it('never goes past 100 slides, nor more corners than slides', () => {
    expect(allocatePresenters(3, 100, kept)).toEqual({ take: [], corners: 3 })
    expect(ids(allocatePresenters(4, 98, kept))).toEqual(['t', 'c'])
    expect(allocatePresenters(30, 5, kept).corners).toBe(5)
  })
})

describe('placeInserts', () => {
  const long = 'one two three four five six seven eight'
  const words = [long, long, 'Part two', long, long, long]

  it('puts the title after the first slide, the closing at the end and the section after a section break', () => {
    expect(placeInserts([kept[0]!, kept[2]!, kept[3]!], words)).toEqual([
      { layout_id: 't', after: 1 },
      { layout_id: 's', after: 3 },
      { layout_id: 'e', after: 6 },
    ])
  })

  it('spreads the others evenly inside the deck', () => {
    const nine = Array.from({ length: 9 }, () => long)
    const spread = placeInserts([{ id: 'a', archetype: 'content' }, { id: 'b', archetype: 'quote' }], nine)
    expect(spread.map((i) => i.after)).toEqual([3, 6])
  })

  it('spreads a section presenter when the deck has no section break, and copes with one slide', () => {
    expect(placeInserts([kept[2]!], [long, long, long, long])).toEqual([{ layout_id: 's', after: 2 }])
    expect(placeInserts([kept[0]!, kept[1]!], [long])).toEqual([
      { layout_id: 't', after: 1 },
      { layout_id: 'c', after: 1 },
    ])
  })
})

describe('uiWords', () => {
  it('collects the text of a slide’s elements', () => {
    const ui = { elements: [{ type: 'text', runs: [{ text: 'Hello ' }, { text: 'there' }] }], components: [{ elements: [{ type: 'text', text: 'friend' }] }] }
    expect(uiWords(ui).trim().split(/\s+/)).toEqual(['Hello', 'there', 'friend'])
  })
})

describe('neighboursOfInserts', () => {
  it('names the slides a title or closing presenter will stand next to', () => {
    expect(neighboursOfInserts(kept, 10)).toEqual([0, 1, 9])
    expect(neighboursOfInserts([kept[1]!], 10)).toEqual([])
    expect(neighboursOfInserts(kept, 1)).toEqual([0])
  })
})
