import { describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import PresenterSettings from '@/components/create/steps/PresenterSettings.vue'
import { provideDeckNarration, type DeckNarration } from '@/components/editor/inspector/narration/useDeckNarration'
import { provideDeckAvatars, type DeckAvatars } from '@/components/editor/inspector/video/useDeckAvatars'

const t = vi.hoisted(() => ({
  listTtsVoices: vi.fn(),
  getDeckVoice: vi.fn(),
  setDeckVoice: vi.fn(),
}))
vi.mock('@/api/tts', async (orig) => ({ ...(await orig<object>()), ...t }))

function mountIt(opts: { recorded?: boolean } = {}) {
  t.listTtsVoices.mockResolvedValue({ default: 'Kore', sample_language: 'it', voices: [{ id: 'Kore', gender: 'female', style: 'firm' }, { id: 'Puck', gender: 'male', style: 'upbeat' }] })
  t.getDeckVoice.mockResolvedValue({ voice: 'Puck' })
  t.setDeckVoice.mockImplementation((_id: string, voice: string | null) => Promise.resolve({ voice }))
  const setLanguage = vi.fn()
  const mutate = vi.fn()
  const narration = {
    languages: ref([{ code: 'en-US', name: 'English' }]),
    language: ref('en-US'),
    languageName: ref('English'),
    languageUnsupported: ref(false),
    setLanguage,
    tts: ref({ audios: opts.recorded ? [{ slide_index: 0 }] : [] }),
  }
  const avatars = { videos: ref({ portrait: null, videos: [] }), portraitMut: { isPending: ref(false), mutate } }
  const Host = defineComponent({
    setup() {
      provideDeckNarration(narration as unknown as DeckNarration)
      provideDeckAvatars(avatars as unknown as DeckAvatars)
      return () => h(PresenterSettings, { deckId: 'd1', running: false, avatarWork: true })
    },
  })
  return { wrapper: mount(Host, { global: { plugins: [[VueQueryPlugin, { queryClient: new QueryClient() }]] }, attachTo: document.body }), setLanguage, mutate }
}

describe('PresenterSettings', () => {
  it('has no language (it is chosen and shown on step 1 only) and saves a new portrait', async () => {
    const { wrapper, mutate } = mountIt()
    expect(wrapper.find('[data-testid="setup-language"]').exists()).toBe(false)
    expect(wrapper.find('select').exists()).toBe(false)
    expect(wrapper.findAll('[role="combobox"]').filter((c) => c.attributes('data-testid') !== 'voice-trigger')).toHaveLength(0)
    expect(wrapper.find('[data-testid="setup-portrait"]').exists()).toBe(true)
    const input = wrapper.get('[data-testid="portrait-input"]')
    const file = new File(['x'], 'p.png', { type: 'image/png' })
    Object.defineProperty(input.element, 'files', { value: [file], configurable: true })
    await input.trigger('change')
    expect(mutate).toHaveBeenCalledWith(file)
  })

  it('shows the deck voice and saves a new one', async () => {
    const { wrapper } = mountIt()
    await flushPromises()
    expect(wrapper.get('[data-testid="voice-trigger"]').text()).toContain('Puck')
    await wrapper.get('[data-testid="voice-trigger"]').trigger('click')
    await flushPromises()
    expect(document.body.querySelector('[data-testid="voice-Puck"]')!.getAttribute('aria-selected')).toBe('true')
    document.body.querySelector<HTMLElement>('[data-testid="voice-Kore"]')!.click()
    await flushPromises()
    // Kore is the default voice: the deck goes back to it.
    expect(t.setDeckVoice).toHaveBeenCalledWith('d1', null)
    expect(wrapper.get('[data-testid="voice-trigger"]').text()).toContain('Kore')
    wrapper.unmount()
  })
  it('locks the voice once narration is recorded', async () => {
    const { wrapper } = mountIt({ recorded: true })
    await flushPromises()
    expect(wrapper.get('[data-testid="voice-trigger"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-testid="setup-voice-locked"]').exists()).toBe(true)
  })
})
