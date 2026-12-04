import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import NewPresenterStep from '@/components/create/NewPresenterStep.vue'
import type { CreateOptions } from '@/components/create/options'

const base: CreateOptions = {
  duration: '', durationCustom: false, images: '', videos: '3', language: 'English', tone: 'default', verbosity: 'standard',
  instructions: '', includeTitleSlide: false, includeTableOfContents: false, webSearch: false, voice: '', animate: true,
}
const { listTtsVoices } = vi.hoisted(() => ({ listTtsVoices: vi.fn().mockResolvedValue({
  default: 'Kore',
  sample_language: 'it',
  voices: [
    { id: 'Kore', gender: 'female', style: 'firm' },
    { id: 'Puck', gender: 'male', style: 'upbeat' },
  ],
}) }))
vi.mock('@/api/tts', () => ({ listTtsVoices, voiceSampleUrl: (v: string) => `/sample/${v}` }))
const photo = new File(['x'], 'p.png', { type: 'image/png' })
const mountStep = (extra: Record<string, unknown> = {}) =>
  mount(NewPresenterStep, {
    props: { modelValue: photo, options: base, wants: true, ...extra },
    global: { plugins: [[VueQueryPlugin, { queryClient: new QueryClient() }]] },
    attachTo: document.body,
  })
const inBody = (sel: string) => document.body.querySelector<HTMLElement>(sel)
const openVoices = async (w: ReturnType<typeof mountStep>) => {
  await w.get('[data-testid="voice-trigger"]').trigger('click')
  await flushPromises()
}

describe('NewPresenterStep', () => {
  afterEach(() => {
    document.body.innerHTML = ''
  })
  it('shows the import note and caps videos when given a slide count', () => {
    const w = mountStep({ slideCount: 2 })
    expect(w.get('[data-testid="presenter-note"]').text()).toContain('2 presenter videos')
    expect(w.get('[aria-label="Presenter video count"]').findAll('[role="radio"]').map((r) => r.text())).toEqual(['10%', '30%', '50%', '80%', 'All'])
    expect(w.find('[data-testid="presenter-choice-photo"]').exists()).toBe(true)
  })
  it('keeps the usual note without a slide count', () => {
    const w = mountStep()
    expect(w.get('[data-testid="presenter-note"]').text()).toContain('Adds 3 presenter videos')
  })
  it('offers the voices above the presenter choice in a dropdown, the default chosen, and saves a pick in the options', async () => {
    const w = mountStep()
    await flushPromises()
    const html = w.html()
    expect(html.indexOf('voice-picker')).toBeLessThan(html.indexOf('presenter-choice-photo'))
    expect(w.get('[data-testid="voice-trigger"]').text()).toContain('Kore')
    await openVoices(w)
    expect(inBody('[data-testid="voice-Kore"]')!.getAttribute('aria-selected')).toBe('true')
    inBody('[data-testid="voice-Puck"]')!.click()
    await flushPromises()
    const sent = w.emitted('update:options')!.at(-1)![0] as CreateOptions
    expect(sent.voice).toBe('Puck')
    expect(inBody('[data-testid="voice-Puck"]')).toBeNull()
  })
  it('filters voices by gender', async () => {
    const w = mountStep()
    await flushPromises()
    await openVoices(w)
    inBody('[data-testid="voice-filter-male"]')!.click()
    await flushPromises()
    expect(inBody('[data-testid="voice-Kore"]')).toBeNull()
    expect(inBody('[data-testid="voice-Puck"]')).not.toBeNull()
  })
  it('searches voices by name and style, and says when nothing matches', async () => {
    const w = mountStep()
    await flushPromises()
    await openVoices(w)
    const search = inBody('[data-testid="voice-search"]') as HTMLInputElement
    search.value = 'upb'
    search.dispatchEvent(new Event('input'))
    await flushPromises()
    expect(inBody('[data-testid="voice-Kore"]')).toBeNull()
    expect(inBody('[data-testid="voice-Puck"]')).not.toBeNull()
    search.value = 'zzz'
    search.dispatchEvent(new Event('input'))
    await flushPromises()
    expect(inBody('[data-testid="voice-none"]')).not.toBeNull()
  })
})
