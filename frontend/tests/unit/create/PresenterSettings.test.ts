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

function mountIt(opts: { deckLanguage?: string; languageOk?: boolean; unsupported?: boolean; recorded?: boolean } = {}) {
  t.listTtsVoices.mockResolvedValue({ default: 'Kore', sample_language: 'it', voices: [{ id: 'Kore', gender: 'female', style: 'firm' }, { id: 'Puck', gender: 'male', style: 'upbeat' }] })
  t.getDeckVoice.mockResolvedValue({ voice: 'Puck' })
  t.setDeckVoice.mockImplementation((_id: string, voice: string | null) => Promise.resolve({ voice }))
  const setLanguage = vi.fn()
  const mutate = vi.fn()
  const narration = {
    languages: ref([{ code: 'en-US', name: 'English' }]),
    language: ref(opts.unsupported ? '' : 'en-US'),
    languageName: ref(opts.unsupported ? '' : 'English'),
    languageUnsupported: ref(opts.unsupported ?? false),
    setLanguage,
    tts: ref({ audios: opts.recorded ? [{ slide_index: 0 }] : [] }),
  }
  const avatars = { videos: ref({ portrait: null, videos: [] }), portraitMut: { isPending: ref(false), mutate } }
  const Host = defineComponent({
    setup() {
      provideDeckNarration(narration as unknown as DeckNarration)
      provideDeckAvatars(avatars as unknown as DeckAvatars)
      return () => h(PresenterSettings, { deckId: 'd1', running: false, languageOk: opts.languageOk ?? true, avatarWork: true, deckLanguage: opts.deckLanguage ?? 'English' })
    },
  })
  return { wrapper: mount(Host, { global: { plugins: [[VueQueryPlugin, { queryClient: new QueryClient() }]] } }), setLanguage, mutate }
}

describe('PresenterSettings', () => {
  it('shows the deck language read only (chosen on step 1) and saves a new portrait', async () => {
    const { wrapper, mutate } = mountIt({ deckLanguage: 'Italian (Italiano)' })
    expect(wrapper.get('[data-testid="setup-language-value"]').text()).toContain('Italian (Italiano)')
    expect(wrapper.find('select').exists()).toBe(false)
    expect(wrapper.find('[role="combobox"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="setup-language-unsupported"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="setup-portrait"]').exists()).toBe(true)
    const input = wrapper.get('[data-testid="portrait-input"]')
    const file = new File(['x'], 'p.png', { type: 'image/png' })
    Object.defineProperty(input.element, 'files', { value: [file], configurable: true })
    await input.trigger('change')
    expect(mutate).toHaveBeenCalledWith(file)
  })

  it('says so when the voice does not speak the deck language', () => {
    const { wrapper } = mountIt({ deckLanguage: 'Quechua (Runasimi)', languageOk: false, unsupported: true })
    expect(wrapper.get('[data-testid="setup-language-unsupported"]').text()).toContain('The voice doesn’t speak Quechua (Runasimi)')
  })
  it('shows the deck voice and saves a new one', async () => {
    const { wrapper } = mountIt()
    await flushPromises()
    expect(wrapper.get('[data-testid="voice-Puck"]').attributes('aria-checked')).toBe('true')
    await wrapper.get('[data-testid="voice-Kore"]').trigger('click')
    await flushPromises()
    // Kore is the default voice: the deck goes back to it.
    expect(t.setDeckVoice).toHaveBeenCalledWith('d1', null)
    expect(wrapper.get('[data-testid="voice-Kore"]').attributes('aria-checked')).toBe('true')
  })
  it('locks the voice once narration is recorded', async () => {
    const { wrapper } = mountIt({ recorded: true })
    await flushPromises()
    expect(wrapper.get('[data-testid="voice-Kore"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-testid="setup-voice-locked"]').exists()).toBe(true)
  })
})
