import { describe, expect, it } from 'vitest'
import { getElementAtSelection, type ElementSelection, type RawUi } from '@/slide-editor/model'
import { inlineEditUi, startInlineEdit } from '@/slide-editor/tiptapRuns'
import { templateV2UiToHtmlFragment } from '@/render/legacy/lib/template-v2-json-to-html'

// An imported PowerPoint card: a container holding its text as a flow child.
function uiWithCard(): RawUi {
  return {
    background: { color: 'FFFFFF' },
    components: [
      {
        id: 'imported',
        description: 'Imported slide',
        position: { x: 0, y: 0 },
        elements: [
          {
            type: 'container',
            position: { x: 600, y: 100 },
            size: { width: 200, height: 100 },
            padding: { top: 5, right: 10, bottom: 5, left: 10 },
            alignment: { horizontal: 'center', vertical: 'middle' },
            fill: { color: '#414E77' },
            child: {
              type: 'text',
              name: 'Card 3',
              font: { family: 'Arial', size: 20, color: '#FFFFFF' },
              // As imported: the card's content box, with the text's own vertical anchor.
              size: { width: 180, height: 90 },
              alignment: { horizontal: 'center', vertical: 'middle' },
              runs: [{ text: 'Card' }],
              decorative: true,
              min_length: 0,
              max_length: 50,
            },
          },
        ],
      },
    ],
  } as RawUi
}

const childSel: ElementSelection = { kind: 'element', componentIndex: 0, elementPath: [0, 0] }

describe('inline editing the text of a container', () => {
  it('opens on the child and keeps it inside the card after a commit', () => {
    const ui = uiWithCard()
    expect(getElementAtSelection(ui, childSel)?.type).toBe('text')
    const session = startInlineEdit(ui, childSel, 's1')!
    expect(session).not.toBeNull()
    const doc = {
      type: 'doc',
      content: [{ type: 'paragraph', attrs: { textAlign: 'center' }, content: [{ type: 'text', text: 'Cards' }] }],
    }
    const next = inlineEditUi(session, doc)!
    const container = getElementAtSelection(next, { ...childSel, elementPath: [0] })!
    expect(container.position).toEqual({ x: 600, y: 100 })
    const child = container.child as Record<string, unknown>
    expect((child.runs as Array<{ text: string }>)[0]!.text).toBe('Cards')
    // The committed frame is relative to the container (left padding, vertically centred),
    // never the card's slide position.
    const position = child.position as { x: number; y: number }
    expect(position.x).toBeCloseTo(10, 0)
    expect(position.y).toBeLessThan(100)
    expect((child.size as { width: number }).width).toBe(180)
    expect((child.alignment as { vertical: string }).vertical).toBe('middle')
    const html = templateV2UiToHtmlFragment(next as never) ?? ''
    expect(html).toContain('Cards')
  })
})
