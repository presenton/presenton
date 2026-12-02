import { describe, expect, it } from 'vitest'
import { templateV2UiToHtmlFragment } from '@/render/legacy/lib/template-v2-json-to-html'
import {
  applicableParagraphs,
  bulletLabels,
  formatBulletNumber,
  lineCount,
  paragraphBlocks,
  splitRunsIntoLines,
} from '@/render/legacy/lib/text-paragraphs'

function render(element: Record<string, unknown>): string {
  return templateV2UiToHtmlFragment({
    background: { color: 'FFFFFF' },
    components: [],
    elements: [
      {
        type: 'text',
        name: 'Body',
        position: { x: 10, y: 10 },
        size: { width: 400, height: 200 },
        font: { size: 20, family: 'Arial', color: '#112233' },
        alignment: { horizontal: 'left' },
        decorative: true,
        min_length: 0,
        max_length: 500,
        ...element,
      },
    ],
  } as never) ?? ''
}

describe('text paragraph helpers', () => {
  it('splits runs into lines keeping each piece its run font', () => {
    const lines = splitRunsIntoLines([
      { text: 'One\nTw', font: { bold: true } },
      { text: 'o\n' },
    ])
    expect(lines.map((line) => line.map((run) => run.text))).toEqual([['One'], ['Tw', 'o'], ['']])
    expect(lines[1][0].font).toEqual({ bold: true })
    expect(lineCount([{ text: 'One\nTw' }, { text: 'o\n' }])).toBe(3)
  })

  it('applies paragraphs only when they match the line count', () => {
    expect(applicableParagraphs([{}, {}], 2)).toHaveLength(2)
    expect(applicableParagraphs([{}], 2)).toBeNull()
    expect(applicableParagraphs(undefined, 1)).toBeNull()
    expect(applicableParagraphs(['x'], 1)).toBeNull()
  })

  it('joins soft line breaks into the paragraph before', () => {
    const lines = splitRunsIntoLines([{ text: 'a\nb\nc' }])
    const blocks = paragraphBlocks(lines, [{ alignment: 'center' }, { continues: true }, {}])
    expect(blocks.map((block) => block.lineIndexes)).toEqual([[0, 1], [2]])
  })

  it('numbers consecutive numbered paragraphs and restarts after others', () => {
    expect(
      bulletLabels([
        { bullet: { number: 'arabic-period' } },
        { bullet: { number: 'arabic-period' } },
        { bullet: { char: '•' } },
        { bullet: { number: 'alpha-lower-period', start_at: 3 } },
        {},
      ]),
    ).toEqual(['1.', '2.', '•', 'c.', null])
    expect(formatBulletNumber('roman-upper-period', 14)).toBe('XIV.')
    expect(formatBulletNumber('alpha-lower-period', 28)).toBe('ab.')
    expect(formatBulletNumber('arabic-paren', 2)).toBe('2)')
  })
})

describe('text element with paragraphs', () => {
  it('renders one block per paragraph with its own alignment and spacing', () => {
    const html = render({
      runs: [{ text: 'Intro\nCentred\nsoft' }],
      paragraphs: [
        { space_after: 6 },
        { alignment: 'center', space_before: 12 },
        { continues: true },
      ],
    })
    expect(html).toContain('<div style="display:block;text-align:left;padding-bottom:6px;">')
    expect(html).toContain('<div style="display:block;text-align:center;padding-top:12px;">')
    expect(html).toMatch(/Centred<\/span><br><span[^>]*>soft</)
  })

  it('draws a hanging bullet before the text', () => {
    const html = render({
      runs: [{ text: 'Point' }],
      paragraphs: [{ indent: 24, first_line: -24, bullet: { char: '▪', color: '#FF0000', size: 0.8 } }],
    })
    expect(html).toContain('padding-left:24px;text-indent:-24px;')
    expect(html).toMatch(/<span style="[^"]*font-size:16px;color:#FF0000;display:inline-block;min-width:24px;[^"]*">▪<\/span>/)
  })

  it('keeps the height of an empty paragraph', () => {
    const html = render({ runs: [{ text: 'a\n\nb' }], paragraphs: [{}, {}, {}] })
    expect(html).toContain('​</span></div>')
  })

  it('renders as before when the paragraphs do not match the text', () => {
    const plain = render({ runs: [{ text: 'a\nb' }] })
    const mismatched = render({ runs: [{ text: 'a\nb' }], paragraphs: [{ alignment: 'center' }] })
    expect(mismatched).toBe(plain)
    expect(plain).not.toContain('text-align:center')
  })
})
