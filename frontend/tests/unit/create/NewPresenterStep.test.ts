import { describe, expect, it, vi } from 'vitest'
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
  })

describe('NewPresenterStep', () => {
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
  it('offers the voices above the presenter choice, the default checked, and saves a pick in the options', async () => {
    const w = mountStep()
    await flushPromises()
    const html = w.html()
    expect(html.indexOf('voice-picker')).toBeLessThan(html.indexOf('presenter-choice-photo'))
    expect(w.get('[data-testid="voice-Kore"]').attributes('aria-checked')).toBe('true')
    await w.get('[data-testid="voice-Puck"]').trigger('click')
    const sent = w.emitted('update:options')!.at(-1)![0] as CreateOptions
    expect(sent.voice).toBe('Puck')
  })
  it('filters voices by gender', async () => {
    const w = mountStep()
    await flushPromises()
    await w.get('[data-testid="voice-filter-male"]').trigger('click')
    expect(w.find('[data-testid="voice-Kore"]').exists()).toBe(false)
    expect(w.find('[data-testid="voice-Puck"]').exists()).toBe(true)
  })
})
