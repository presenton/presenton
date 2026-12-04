import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import GenerationOptions from '@/components/create/GenerationOptions.vue'
import type { CreateOptions } from '@/components/create/options'

const base: CreateOptions = {
  duration: '', durationCustom: false, images: '', videos: '', language: 'English', tone: 'default', verbosity: 'standard',
  instructions: '', includeTitleSlide: false, includeTableOfContents: false, webSearch: false, voice: '', animate: true,
}
const videos = (w: ReturnType<typeof mount>) => w.get('[aria-label="Presenter video count"]')

describe('GenerationOptions videos', () => {
  it('keeps the choice, disabled, until there is a photo', () => {
    const w = mount(GenerationOptions, { props: { modelValue: { ...base, videos: '50%' }, hasPhoto: false } })
    const radios = videos(w).findAll('[role="radio"]')
    expect(radios.find((r) => r.attributes('aria-checked') === 'true')?.text()).toBe('50%')
    expect(radios.every((r) => r.attributes('disabled') !== undefined)).toBe(true)
    expect((w.get('#opt-videos').element as HTMLInputElement).disabled).toBe(true)
    expect(w.text()).toContain('Add a presenter photo to choose')
  })
  it('has no zero: voice only is the way to have no presenter videos', async () => {
    const w = mount(GenerationOptions, { props: { modelValue: base, hasPhoto: true } })
    expect(w.get('#opt-videos').attributes('aria-label')).toBe('Presenter video count, from 1 to 100')
    await w.get('#opt-videos').setValue('0')
    expect((w.emitted('update:modelValue')!.at(-1)![0] as CreateOptions).videos).toBe('50%')
  })
  it('works as before with a photo', async () => {
    const w = mount(GenerationOptions, { props: { modelValue: base, hasPhoto: true } })
    const radios = videos(w).findAll('[role="radio"]')
    expect(radios[0]!.attributes('disabled')).toBeUndefined()
    await radios[1]!.trigger('click')
    expect((w.emitted('update:modelValue')![0]![0] as CreateOptions).videos).toBe('30%')
  })
  it('has no language select', () => {
    expect(mount(GenerationOptions, { props: { modelValue: base, hasPhoto: true } }).find('#opt-language').exists()).toBe(false)
  })
  it('offers shares of the deck', () => {
    const w = mount(GenerationOptions, { props: { modelValue: base, hasPhoto: true } })
    expect(videos(w).findAll('[role="radio"]').map((r) => r.text())).toEqual(['10%', '30%', '50%', '80%', 'All'])
  })
  it('goes back to 50% when the exact count is cleared', async () => {
    const w = mount(GenerationOptions, { props: { modelValue: { ...base, videos: '3' }, hasPhoto: true } })
    await w.get('#opt-videos').setValue('')
    expect((w.emitted('update:modelValue')!.at(-1)![0] as CreateOptions).videos).toBe('50%')
  })
  it('leaves the exact count empty while a share is picked', () => {
    const w = mount(GenerationOptions, { props: { modelValue: { ...base, videos: '30%' }, hasPhoto: true } })
    const input = w.get('#opt-videos')
    expect((input.element as HTMLInputElement).value).toBe('')
    expect(input.classes()).not.toContain('border-accent')
  })
  it('caps the count but keeps the shares with max-videos', async () => {
    const w = mount(GenerationOptions, { props: { modelValue: base, hasPhoto: true, maxVideos: 4 } })
    const labels = videos(w).findAll('[role="radio"]').map((r) => r.text())
    expect(labels).toEqual(['10%', '30%', '50%', '80%', 'All'])
    await w.get('#opt-videos').setValue('9')
    expect((w.emitted('update:modelValue')!.at(-1)![0] as CreateOptions).videos).toBe('4')
  })
})
