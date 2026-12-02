import { describe, expect, it } from 'vitest'
import type { JSONContent } from '@tiptap/vue-3'
import { getElementAtSelection, type ElementSelection, type RawUi } from '@/slide-editor/model'
import { docToParagraphs, docToRuns, inlineEditUi, runsToDoc, startInlineEdit } from '@/slide-editor/tiptapRuns'
import { uiWithText } from './fixtures'

const sel: ElementSelection = { kind: 'element', componentIndex: 0, elementPath: [0] }

function uiWithParagraphText(extra: Record<string, unknown> = {}): RawUi {
  const ui = uiWithText() as Record<string, unknown>
  const component = (ui.components as Record<string, unknown>[])[0]!
  return {
    ...ui,
    components: [
      {
        ...component,
        elements: [
          {
            type: 'text',
            name: 'Body',
            position: { x: 0, y: 0 },
            size: { width: 400, height: 200 },
            font: { family: 'Arial', size: 20, color: '#111111' },
            alignment: { horizontal: 'left' },
            runs: [{ text: 'Intro\nCentred\nsoft' }],
            paragraphs: [
              { space_after: 6, bullet: { char: '•' }, indent: 20, first_line: -20 },
              { alignment: 'center' },
              { continues: true },
            ],
            ...extra,
          },
        ],
      },
    ],
  } as RawUi
}

const paragraphNodes = (doc: JSONContent) => (doc.content ?? []).filter((n) => n.type === 'paragraph')

describe('paragraphs in the inline editor', () => {
  it('opens one Tiptap paragraph per paragraph, soft breaks as hard breaks', () => {
    const doc = runsToDoc([{ text: 'Intro\nCentred\nsoft' }], false, {
      align: 'left',
      paragraphs: [{ space_after: 6, bullet: { char: '•' } }, { alignment: 'center' }, { continues: true }],
    })
    const nodes = paragraphNodes(doc)
    expect(nodes).toHaveLength(2)
    expect(nodes[0]!.attrs).toEqual({ textAlign: 'left', paragraphFormat: { space_after: 6, bullet: { char: '•' }, label: '•' } })
    expect(nodes[1]!.attrs).toEqual({ textAlign: 'center' })
    expect(nodes[1]!.content?.map((n) => n.type)).toEqual(['text', 'hardBreak', 'text'])
  })

  it('keeps leading empty paragraphs (room left for a picture above the text)', () => {
    const font = { size: 24, family: 'Century Gothic' }
    const paragraphs = [
      { alignment: 'justify' as const, space_after: 5.76 },
      { alignment: 'justify' as const, space_after: 5.76 },
      { alignment: 'justify' as const, space_after: 5.76 },
      { alignment: 'justify' as const, space_after: 5.76 },
    ]
    const doc = runsToDoc([{ text: '\n\n\nText', font }], false, { align: 'justify', paragraphs })
    expect(paragraphNodes(doc)).toHaveLength(4)
    expect(docToRuns(doc, false).map((r) => ('text' in r ? r.text : '')).join('')).toBe('\n\n\nText')
    expect(docToParagraphs(doc)).toEqual(paragraphs)
  })

  it('round-trips runs and paragraphs', () => {
    const paragraphs = [{ space_after: 6, alignment: 'left' as const }, { alignment: 'center' as const }, { continues: true }]
    const doc = runsToDoc([{ text: 'Intro\nCentred\nsoft' }], false, { align: 'left', paragraphs })
    expect(docToRuns(doc, false).map((r) => ('text' in r ? r.text : '')).join('')).toBe('Intro\nCentred\nsoft')
    expect(docToParagraphs(doc)).toEqual(paragraphs)
  })

  it('without paragraphs the doc is unchanged (one paragraph, hard breaks)', () => {
    const doc = runsToDoc([{ text: 'a\nb' }], false, { align: 'left' })
    expect(paragraphNodes(doc)).toHaveLength(1)
    expect(docToParagraphs(doc)).toEqual([{ alignment: 'left' }, { continues: true }])
  })

  it('stores edited paragraphs, keeping properties of a paragraph split with Enter', () => {
    const ui = uiWithParagraphText()
    const session = startInlineEdit(ui, sel, 's1')!
    expect(session.paragraphs).toHaveLength(3)
    // Enter at the end of "Intro": Tiptap copies the paragraph attributes (keepOnSplit).
    const [first, ...rest] = paragraphNodes(session.doc)
    const split: JSONContent = { ...first!, content: [{ type: 'text', text: 'New' }] }
    const next = inlineEditUi(session, { type: 'doc', content: [first!, split, ...rest] })!
    const element = getElementAtSelection(next, sel)!
    expect((element.runs as Array<{ text: string }>).map((r) => r.text).join('')).toBe('Intro\nNew\nCentred\nsoft')
    expect(element.paragraphs).toEqual([
      { space_after: 6, bullet: { char: '•' }, indent: 20, first_line: -20, alignment: 'left' },
      { space_after: 6, bullet: { char: '•' }, indent: 20, first_line: -20, alignment: 'left' },
      { alignment: 'center' },
      { continues: true },
    ])
    expect((element.alignment as Record<string, unknown>).horizontal).toBe('left')
  })

  it('does not commit when nothing changed', () => {
    const session = startInlineEdit(uiWithParagraphText(), sel, 's1')!
    expect(inlineEditUi(session, session.doc)).toBeNull()
  })

  it('plain text gains paragraphs only when its paragraphs get different alignments', () => {
    const ui = uiWithParagraphText({ paragraphs: undefined, runs: [{ text: 'a\nb' }] })
    const session = startInlineEdit(ui, sel, 's1')!
    const doc: JSONContent = {
      type: 'doc',
      content: [
        { type: 'paragraph', attrs: { textAlign: 'left' }, content: [{ type: 'text', text: 'a' }] },
        { type: 'paragraph', attrs: { textAlign: 'center' }, content: [{ type: 'text', text: 'b' }] },
      ],
    }
    const element = getElementAtSelection(inlineEditUi(session, doc)!, sel)!
    expect(element.paragraphs).toEqual([{ alignment: 'left' }, { alignment: 'center' }])

    const same = getElementAtSelection(
      inlineEditUi(session, {
        type: 'doc',
        content: [{ type: 'paragraph', attrs: { textAlign: 'right' }, content: [{ type: 'text', text: 'ab' }] }],
      })!,
      sel,
    )!
    expect(same.paragraphs).toBeUndefined()
    expect((same.alignment as Record<string, unknown>).horizontal).toBe('right')
  })
})
