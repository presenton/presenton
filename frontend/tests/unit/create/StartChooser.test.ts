import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import StartChooser from '@/components/create/StartChooser.vue'
import { usePowerPointStart } from '@/composables/usePowerPointStart'

const m = vi.hoisted(() => ({ checkFonts: vi.fn(), prepareImport: vi.fn() }))
vi.mock('@/api/templateImport', async (orig) => ({ ...(await orig<object>()), checkFonts: m.checkFonts, prepareImport: m.prepareImport }))

const PREVIEW = { slide_image_urls: ['/a.png', '/b.png'], modified_pptx_url: '/m.pptx', fonts: {}, original_slide_count: 2 }
const deck = () => new File(['x'], 'acme.pptx')

async function mountChooser() {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { template: '<div />' } }] })
  const start = usePowerPointStart()
  const wrapper = mount(StartChooser, { props: { start }, global: { plugins: [router], stubs: { PageHeader: true, DotBackground: true } } })
  await flushPromises()
  return { wrapper, start }
}

beforeEach(() => {
  m.checkFonts.mockReset().mockResolvedValue([])
  m.prepareImport.mockReset().mockResolvedValue(PREVIEW)
})

describe('StartChooser', () => {
  it('opens on the upload, with the topic path as a link and no mode cards yet', async () => {
    const { wrapper } = await mountChooser()
    expect(wrapper.find('[data-testid="import-dropzone"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="start-mode-both"]').exists()).toBe(false)
    await wrapper.get('[data-testid="start-choose-topic"]').trigger('click')
    expect(wrapper.emitted('choose')).toEqual([['topic']])
  })

  it('after the upload shows the slides and the modes, content + template preselected', async () => {
    const { wrapper, start } = await mountChooser()
    await start.selectFile(deck())
    await flushPromises()
    expect(wrapper.findAll('[data-testid="pptx-thumbs"] img')).toHaveLength(2)
    expect(wrapper.get('[data-testid="start-mode-both"]').attributes('aria-checked')).toBe('true')
    await wrapper.get('[data-testid="start-continue"]').trigger('click')
    expect(wrapper.emitted('choose')).toEqual([['both']])
  })

  it('continues with the picked mode', async () => {
    const { wrapper, start } = await mountChooser()
    await start.selectFile(deck())
    await flushPromises()
    await wrapper.get('[data-testid="start-mode-content"]').trigger('click')
    await wrapper.get('[data-testid="start-continue"]').trigger('click')
    expect(wrapper.emitted('choose')).toEqual([['content']])
  })

  it('offers the template-only mode', async () => {
    const { wrapper, start } = await mountChooser()
    await start.selectFile(deck())
    await flushPromises()
    await wrapper.get('[data-testid="start-mode-template"]').trigger('click')
    await wrapper.get('[data-testid="start-continue"]').trigger('click')
    expect(wrapper.emitted('choose')).toEqual([['template']])
  })

  it('shows the error under the dropzone for a file that is not a PowerPoint, with no modes', async () => {
    const { wrapper, start } = await mountChooser()
    await start.selectFile(new File(['x'], 'notes.pdf'))
    await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="start-continue"]').exists()).toBe(false)
  })
})
