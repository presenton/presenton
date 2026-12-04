import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DOMWrapper, flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@/api/errors'
import { useSessionStore } from '@/stores/session'
import type { GenerationMode } from '@/api/next-routes'
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'

vi.mock('@/render/SlideView.vue', () => ({
  default: { props: ['slide'], template: '<div data-testid="slide-view" :data-slide="slide.id" />' },
}))

import NewView from '@/views/NewView.vue'

const m = vi.hoisted(() => ({
  uploadFiles: vi.fn(),
  decomposeFiles: vi.fn(),
  createPresentation: vi.fn(),
  listTemplates: vi.fn(),
  uploadPortrait: vi.fn(),
  checkFonts: vi.fn(),
  prepareImport: vi.fn(),
  importPresentation: vi.fn(),
  startImport: vi.fn(),
  addPresenterSlides: vi.fn(),
  getPresenterLayouts: vi.fn(),
  deleteTemplate: vi.fn(),
  getTask: vi.fn(),
  generateSpeakerNotes: vi.fn(),
  listTtsLanguages: vi.fn(),
  listTtsVoices: vi.fn(),
  setDeckVoice: vi.fn(),
}))
vi.mock('@/api/tasks', async (orig) => ({ ...(await orig<object>()), getTask: m.getTask }))
vi.mock('@/api/speakerNotes', async (orig) => ({ ...(await orig<object>()), generateSpeakerNotes: m.generateSpeakerNotes }))
vi.mock('@/api/videos', () => ({ uploadPortrait: m.uploadPortrait }))
vi.mock('@/api/templateImport', async (orig) => ({ ...(await orig<object>()), checkFonts: m.checkFonts, prepareImport: m.prepareImport, startImport: m.startImport }))
vi.mock('@/api/presentationImport', () => ({ importPresentation: m.importPresentation, addPresenterSlides: m.addPresenterSlides }))
vi.mock('@/api/templates', async (orig) => ({ ...(await orig<typeof import('@/api/templates')>()), listTemplates: m.listTemplates, getPresenterLayouts: m.getPresenterLayouts, deleteTemplate: m.deleteTemplate }))
vi.mock('@/api/files', async (orig) => ({ ...(await orig<typeof import('@/api/files')>()), uploadFiles: m.uploadFiles, decomposeFiles: m.decomposeFiles }))
vi.mock('@/api/tts', async (orig) => ({ ...(await orig<object>()), listTtsLanguages: m.listTtsLanguages, listTtsVoices: m.listTtsVoices, setDeckVoice: m.setDeckVoice }))
vi.mock('@/api/generation', () => ({ createPresentation: m.createPresentation, getGenerationDefaults: vi.fn() }))

const view = { template: '<div />' }
const mounted: { unmount(): void }[] = []
afterEach(() => {
  // Layouts listen on window for Alt+Arrow; leaked ones would react to other tests' keys.
  for (const w of mounted.splice(0)) {
    try {
      w.unmount()
    } catch {
      // already torn down
    }
  }
})

// Most tests want a template already chosen; the Look tests pass '/new'.
async function mountView(generationMode: GenerationMode = 'both', config: Record<string, unknown> = {}, startPath = '/new?template=c1') {
  const pinia = createPinia()
  setActivePinia(pinia)
  useSessionStore().runtime = { configured: true, config, generationMode }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/new', name: 'new', component: NewView },
      { path: '/p/:id/create/:step?', name: 'create', component: view },
      { path: '/p/:id', name: 'editor', component: view },
    ],
  })
  await router.push(startPath)
  await router.isReady()
  const wrapper = mount(NewView, { global: { plugins: [pinia, router, [VueQueryPlugin, { queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }]] }, attachTo: document.body })
  await flushPromises()
  mounted.push(wrapper)
  return { wrapper, router }
}

type W = Awaited<ReturnType<typeof mountView>>['wrapper']
const submitBtn = (w: W) => w.get('button[type="submit"]')
const status = (w: W) => w.get('[role="status"]').text()
/** The deck language shown in the Language and duration section. */
const languageOf = (w: W) => (w.get('#opt-language').element as HTMLSelectElement).value
/** Step 1's Language and duration section. */
const settings = (w: W) => w.get('[data-testid="language-duration"]')
async function typeTopic(w: W, text = 'Quarterly review') {
  await w.get('#create-prompt').setValue(text)
}
/** Enter in the form: Next on the Topic step, Create outline on the Presenter step. This goes all the way. */
async function submit(w: W) {
  const fromTopic = w.get('[data-testid="wizard-primary"]').text().startsWith('Next')
  await w.get('form').trigger('submit')
  await flushPromises()
  if (fromTopic) {
    await w.get('form').trigger('submit')
    await flushPromises()
  }
}
/** Opens a step from the step bar. Presenter stays locked until Topic is complete, so a topic is typed first when it is. */
async function goTo(w: W, key: 'topic' | 'presenter') {
  if (key === 'presenter' && w.get('[data-testid="step-presenter"]').attributes('data-state') === 'locked') await typeTopic(w)
  await w.get(`[data-testid="step-${key}"]`).trigger('click')
  await flushPromises()
}

async function addPhoto(w: W, name = 'me.png') {
  await goTo(w, 'presenter')
  await w.get('[data-testid="presenter-choice-photo"]').trigger('click')
  const input = w.get('[data-testid="portrait-input"]')
  const file = new File(['x'], name, { type: 'image/png' })
  Object.defineProperty(input.element, 'files', { value: [file], configurable: true })
  await input.trigger('change')
  await flushPromises()
  await goTo(w, 'topic')
  return file
}

async function attach(w: W, name = 'brief.pdf') {
  const input = w.get('[data-testid="file-input"]')
  const file = new File(['x'], name, { type: 'application/pdf' })
  Object.defineProperty(input.element, 'files', { value: [file], configurable: true })
  await input.trigger('change')
  return file
}

beforeEach(() => {
  localStorage.clear()
  Object.values(m).forEach((f) => f.mockReset())
  m.listTemplates.mockResolvedValue([{ id: 'c1', name: 'Pitch', kind: 'custom', layouts: [{}] }])
  m.listTtsLanguages.mockResolvedValue([{ code: 'it', name: 'Italian' }, { code: 'en', name: 'English' }, { code: 'es', name: 'Spanish' }])
  m.listTtsVoices.mockResolvedValue({ default: 'Kore', sample_language: 'it', voices: [{ id: 'Kore', gender: 'female', style: 'firm' }, { id: 'Puck', gender: 'male', style: 'upbeat' }] })
  m.setDeckVoice.mockResolvedValue({ voice: 'Puck' })
  m.checkFonts.mockResolvedValue([])
  document.body.innerHTML = ''
  sessionStorage.clear()
})

describe('NewView', () => {
  describe('one step: topic, look and a row of setting chips', () => {
    it('is six steps; the old Avatar & language and Details steps are gone, Presenter is its own step', async () => {
      const { wrapper } = await mountView()
      expect(wrapper.findAll('nav[aria-label="Wizard steps"] ol > li')).toHaveLength(6)
      expect(wrapper.get('[data-testid="steps-compact"]').text()).toContain('1/6')
      expect(wrapper.get('[data-testid="step-presenter"]').text()).toContain('Presenter')
      expect(wrapper.get('[data-testid="step-presenter"]').attributes('data-state')).toBe('locked')
      expect(wrapper.get('[data-testid="step-presenter"]').attributes('title')).toBe('Finish the Topic step first')
      for (const k of ['details', 'look']) expect(wrapper.find(`[data-testid="step-${k}"]`).exists()).toBe(false)
      for (const k of ['outline', 'preview', 'avatar', 'export']) {
        const b = wrapper.get(`[data-testid="step-${k}"]`)
        expect(b.attributes('data-state')).toBe('locked')
        expect(b.attributes('title')).toBe('Create the outline first')
      }
      expect(wrapper.get('[data-testid="step-avatar"]').text()).toContain('Narration')
      expect(wrapper.get('[data-testid="step-avatar"]').text()).not.toMatch(/Required|Optional|Decided/)
      expect(wrapper.text()).not.toContain('Fine-tune details')
    })

    it('orders step 1 as topic, then language and duration, then the template; no example topics', async () => {
      const { wrapper } = await mountView()
      const composer = wrapper.get('[data-testid="dropzone"]').element
      const section = settings(wrapper)
      const look = wrapper.get('[aria-labelledby="new-look-h"]').element
      expect(composer.compareDocumentPosition(section.element) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      expect(section.element.compareDocumentPosition(look) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      expect(section.get('h3').text()).toContain('Language and duration')
      expect(section.find('#opt-language').exists()).toBe(true)
      expect(section.find('[data-testid="duration"]').exists()).toBe(true)
      expect(wrapper.get('#new-look-h').text()).toMatch(/^3/)
      expect(languageOf(wrapper)).toBe('English')
      expect(wrapper.text()).not.toContain('Need a starting point?')
      expect(wrapper.find('[data-testid="chip-language"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="chip-presenter"]').exists()).toBe(false)
    })

    it('has one language for slides, notes and voice: no Auto, only languages the voice speaks', async () => {
      const { wrapper } = await mountView()
      const panel = settings(wrapper)
      const labels = panel.findAll('#opt-language option').map((o) => o.text())
      expect(labels).not.toContain('Auto (English)')
      expect(labels).toEqual(['English', 'Spanish (Español)', 'Italian (Italiano)'])
      expect(panel.text()).toContain('Slides, speaker notes and voice all use this language')
      expect(panel.find('[data-testid="language-no-voice"]').exists()).toBe(false)
    })

    it('keeps a draft language the voice cannot speak selectable, marked slides only', async () => {
      localStorage.setItem('slideshows.newDraft.v1', JSON.stringify({ prompt: 'Kept', options: { language: 'Quechua (Runasimi)' }, savedAt: Date.now() }))
      const { wrapper } = await mountView()
      await flushPromises()
      const labels = settings(wrapper).findAll('#opt-language option').map((o) => o.text())
      expect(labels[0]).toBe('Quechua (Runasimi) — slides only, no voice')
      expect(wrapper.get('[data-testid="language-no-voice"]').text()).toContain('The voice doesn’t speak Quechua (Runasimi)')
    })

    it('starts from the browser language when the UI does not come in it', async () => {
      const spy = vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['es-ES', 'en'])
      try {
        const { wrapper } = await mountView()
        expect(languageOf(wrapper)).toBe('Spanish (Español)')
      } finally {
        spy.mockRestore()
      }
    })

    it('a draft saved with the old Auto language gets the locale language', async () => {
      localStorage.setItem('slideshows.newDraft.v1', JSON.stringify({ prompt: 'Kept', options: { language: 'Auto (English)' }, savedAt: Date.now() }))
      const { wrapper } = await mountView()
      expect(languageOf(wrapper)).toBe('English')
    })

    const pick = (w: W, key: string) => w.get(`[data-testid="duration-${key}"]`).trigger('click')

    it('asks for a duration and keeps the rest under closed Advanced options', async () => {
      const { wrapper } = await mountView()
      expect(wrapper.get('[data-testid="duration-auto"]').attributes('aria-checked')).toBe('true')
      const advanced = wrapper.get('[data-testid="advanced-options"]')
      expect(advanced.attributes('open')).toBeUndefined()
      for (const id of ['#opt-images', '#opt-title', '#opt-toc', '#opt-web', '#opt-animate', '#opt-instructions']) expect(advanced.find(id).exists()).toBe(true)
      for (const k of ['length', 'style', 'extras']) expect(wrapper.find(`[data-testid="chip-${k}"]`).exists()).toBe(false)
    })

    it('sends the slide count for the duration, following the table of contents', async () => {
      m.createPresentation.mockResolvedValue({ id: 'abc' })
      const { wrapper } = await mountView()
      await typeTopic(wrapper)
      await pick(wrapper, 'custom')
      await wrapper.get('#opt-duration').setValue('2')
      expect(wrapper.get('[data-testid="duration-estimate"]').text()).toBe('About 2 slides')
      await wrapper.get('#opt-toc').trigger('click')
      expect(wrapper.get('[data-testid="duration-estimate"]').text()).toBe('About 3 slides')
      await submit(wrapper)
      expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_slides: 3 }))
    })

    it('shows only the cleaned custom value in the box', async () => {
      const { wrapper } = await mountView()
      await pick(wrapper, 'custom')
      const box = wrapper.get('#opt-duration')
      const shown = () => (box.element as HTMLInputElement).value
      for (const [typed, kept] of [['0', ''], ['950', '95'], ['950', '95'], ['1h', '1']] as const) {
        await box.setValue(typed)
        expect(shown()).toBe(kept)
      }
    })

    it('blocks Next while Custom is empty', async () => {
      const { wrapper } = await mountView()
      await typeTopic(wrapper)
      await pick(wrapper, 'custom')
      expect(submitBtn(wrapper).attributes('disabled')).toBeDefined()
      expect(wrapper.find('[data-testid="fix-duration"]').exists()).toBe(true)
    })
  })

  describe('Presenter step', () => {
    it('is a step of its own: a voice, then the presenter, chosen by default, with a clear voice-only choice', async () => {
      const { wrapper } = await mountView()
      await goTo(wrapper, 'presenter')
      expect(wrapper.get('h2').text()).toBe('Who presents?')
      expect(wrapper.find('[data-testid="voice-picker"]').exists()).toBe(true)
      expect(wrapper.get('[data-testid="presenter-choice-photo"]').attributes('aria-checked')).toBe('true')
      expect(wrapper.get('[data-testid="presenter-choice-voice"]').text()).toContain('No presenter — voice only')
      expect(wrapper.get('[data-testid="presenter-choice-voice"]').attributes('aria-checked')).toBe('false')
      expect(wrapper.find('[data-testid="portrait-input"]').exists()).toBe(true)
      // Language is not here: it is on the Topic step.
      expect(wrapper.find('#opt-language').exists()).toBe(false)
    })

    it('Topic has Next: Presenter as its primary, Presenter has Create outline', async () => {
      const { wrapper } = await mountView()
      const primary = () => wrapper.get('[data-testid="wizard-primary"]')
      expect(primary().text()).toBe('Next: Presenter')
      expect(primary().attributes('disabled')).toBeDefined()
      await typeTopic(wrapper)
      expect(primary().attributes('disabled')).toBeUndefined()
      await primary().trigger('click')
      await flushPromises()
      expect(m.createPresentation).not.toHaveBeenCalled()
      expect(wrapper.get('h2').text()).toBe('Who presents?')
      expect(primary().text()).toBe('Create outline')
      expect(primary().classes().join(' ')).toContain('bg-accent')
      await wrapper.get('[data-testid="wizard-back"]').trigger('click')
      expect(wrapper.find('#create-prompt').exists()).toBe(true)
    })

    it('adds a photo; a wrong type is refused and keeps no photo', async () => {
      const { wrapper } = await mountView()
      await goTo(wrapper, 'presenter')
      await wrapper.get('[data-testid="presenter-choice-photo"]').trigger('click')
      const input = wrapper.get('[data-testid="portrait-input"]')
      Object.defineProperty(input.element, 'files', { value: [new File(['x'], 'a.gif', { type: 'image/gif' })], configurable: true })
      await input.trigger('change')
      expect(wrapper.get('[role="alert"]').text()).toMatch(/JPEG, PNG or WebP/)
      expect(wrapper.find('img[alt="Presenter portrait"]').exists()).toBe(false)
      // Chosen, but no photo yet: the step bar and the helper say so instead of "Voice only".
      expect(wrapper.get('[data-testid="step-presenter"]').text()).toContain('Photo needed')
      expect(wrapper.get('[data-testid="presenter-picker-help"]').text()).toBe('Add a photo to continue with a presenter, or choose voice only.')

      await addPhoto(wrapper)
      expect(wrapper.get('[data-testid="step-presenter"]').text()).toContain('Photo set')
    })

    it('says what Create outline will do: its scope, and voice only when no photo came', async () => {
      const { wrapper } = await mountView()
            await goTo(wrapper, 'presenter')
      await wrapper.get('[data-testid="presenter-choice-photo"]').trigger('click')
      const status = () => wrapper.get('[data-testid="wizard-footer"] [role="status"]').text()
      // Either a missing-topic link or the voice-only line; never a silent change of plan.
      expect(status()).toMatch(/Add a topic|voice only/)
    })

    it('clicking a locked step shows why in the footer', async () => {
      const { wrapper } = await mountView()
      await wrapper.get('[data-testid="step-outline"]').trigger('click')
      expect(wrapper.get('[data-testid="wizard-footer"] [role="status"]').text()).toContain('Create the outline first')
    })

    it('choosing voice only drops the photo', async () => {
      const { wrapper } = await mountView()
      await addPhoto(wrapper)
      await goTo(wrapper, 'presenter')
      expect(wrapper.find('img[alt="Presenter portrait"]').exists()).toBe(true)
      await wrapper.get('[data-testid="presenter-choice-voice"]').trigger('click')
      expect(wrapper.find('img[alt="Presenter portrait"]').exists()).toBe(false)
      expect(wrapper.get('[data-testid="presenter-choice-voice"]').attributes('aria-checked')).toBe('true')
    })

    it('chooses how many slides get a presenter video, here and not in Advanced options', async () => {
      const { wrapper } = await mountView()
      await goTo(wrapper, 'presenter')
      // Voice only: no count to choose.
      await wrapper.get('[data-testid="presenter-choice-voice"]').trigger('click')
      expect(wrapper.find('#opt-videos').exists()).toBe(false)
      await addPhoto(wrapper)
      expect(wrapper.find('#opt-videos').exists()).toBe(false)
      await goTo(wrapper, 'presenter')
      expect(wrapper.get('#opt-videos').element).toHaveProperty('disabled', false)
      await wrapper.get('#opt-videos').setValue('3')
      expect(wrapper.get('[data-testid="presenter-note"]').text()).toBe('Adds 3 presenter videos at the Narration step')
      await wrapper.get('#opt-videos').setValue('1')
      expect(wrapper.get('[data-testid="presenter-note"]').text()).toBe('Adds 1 presenter video at the Narration step')
    })

    it('the count is locked until a photo is added', async () => {
      const { wrapper } = await mountView()
      await goTo(wrapper, 'presenter')
      await wrapper.get('[data-testid="presenter-choice-photo"]').trigger('click')
      expect(wrapper.get('#opt-videos').element).toHaveProperty('disabled', true)
      expect(wrapper.text()).toContain('Add a presenter photo to choose')
    })

  })

  it('prefills web search from the runtime config', async () => {
    const { wrapper } = await mountView('both', { WEB_GROUNDING: true })
    expect(wrapper.get('#opt-web').attributes('aria-checked')).toBe('true')
  })

  it('clamps the image count to 0-100, keeping 0 as "none"', async () => {
    const { wrapper } = await mountView()
    const input = wrapper.get('#opt-images')
    await input.setValue('999')
    expect((input.element as HTMLInputElement).value).toBe('100')
    await input.setValue('0')
    expect((input.element as HTMLInputElement).value).toBe('0')
    await input.setValue('')
    expect((input.element as HTMLInputElement).value).toBe('')
  })

  it.each([
    ['Auto', null, null],
    ['None', null, 0],
    [null, '4', 4],
  ] as const)('sends n_images for chip %s / typed %s as %s', async (label, typed, expected) => {
    m.createPresentation.mockResolvedValue({ id: 'abc' })
    const { wrapper } = await mountView()
    await typeTopic(wrapper)
    if (label) {
      const chip = wrapper.findAll('[aria-label="Image count"] [role="radio"]').find((b) => b.text() === label)!
      await chip.trigger('click')
      expect(chip.attributes('aria-checked')).toBe('true')
    }
    if (typed) await wrapper.get('#opt-images').setValue(typed)
    await submit(wrapper)
    expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_images: expected }))
  })

  it.each([
    [null, '2', 2],
  ] as const)('sends n_videos for chip %s / typed %s as %s', async (label, typed, expected) => {
    m.createPresentation.mockResolvedValue({ id: 'abc' })
    const { wrapper } = await mountView()
    await typeTopic(wrapper)
    await addPhoto(wrapper)
    await goTo(wrapper, 'presenter')
    if (label) {
      const chip = wrapper.findAll('[aria-label="Presenter video count"] [role="radio"]').find((b) => b.text() === label)!
      await chip.trigger('click')
      expect(chip.attributes('aria-checked')).toBe('true')
    }
    if (typed) await wrapper.get('#opt-videos').setValue(typed)
    await submit(wrapper)
    expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: expected, n_images: null }))
  })

  it('asks for presenter videos on 50% of the slides unless told otherwise', async () => {
    localStorage.clear()
    m.createPresentation.mockResolvedValue({ id: 'abc' })
    const { wrapper } = await mountView()
    await typeTopic(wrapper)
    await addPhoto(wrapper)
    await goTo(wrapper, 'presenter')
    const checked = wrapper.find('[aria-label="Presenter video count"] [role="radio"][aria-checked="true"]')
    expect(checked.text()).toBe('50%')
    await submit(wrapper)
    expect(localStorage.getItem('slideshows.videoShare.abc')).toBe('50%')
  })

  it.each(['', '0'])('turns an old draft’s "%s" presenter count into 50%%', async (videos) => {
    localStorage.setItem('slideshows.newDraft.v1', JSON.stringify({ prompt: 'Kept', options: { videos }, savedAt: Date.now() }))
    const { wrapper } = await mountView()
    await addPhoto(wrapper)
    await goTo(wrapper, 'presenter')
    expect(wrapper.find('[aria-label="Presenter video count"] [role="radio"][aria-checked="true"]').text()).toBe('50%')
    localStorage.clear()
  })

  it('keeps a presenter share in the browser and leaves the count to the Outline step', async () => {
    localStorage.clear()
    m.createPresentation.mockResolvedValue({ id: 'abc' })
    const { wrapper } = await mountView()
    await typeTopic(wrapper)
    await addPhoto(wrapper)
    await goTo(wrapper, 'presenter')
    await wrapper.findAll('[aria-label="Presenter video count"] [role="radio"]').find((b) => b.text() === '30%')!.trigger('click')
    await submit(wrapper)
    expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: null }))
    expect(localStorage.getItem('slideshows.videoShare.abc')).toBe('30%')
  })

  it('forgets nothing and asks for no videos when voice only follows a share', async () => {
    localStorage.clear()
    m.createPresentation.mockResolvedValue({ id: 'abc' })
    const { wrapper } = await mountView()
    await typeTopic(wrapper)
    await addPhoto(wrapper)
    await goTo(wrapper, 'presenter')
    await wrapper.findAll('[aria-label="Presenter video count"] [role="radio"]').find((b) => b.text() === '30%')!.trigger('click')
    await wrapper.get('[data-testid="presenter-choice-voice"]').trigger('click')
    await submit(wrapper)
    expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 0 }))
    expect(localStorage.getItem('slideshows.videoShare.abc')).toBeNull()
  })

  it('without a presenter photo the videos count is None and disabled, and n_videos is 0', async () => {
    m.createPresentation.mockResolvedValue({ id: 'abc' })
    const { wrapper } = await mountView()
    await typeTopic(wrapper)
    await submit(wrapper)
    expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 0 }))
  })

  it('uploads the presenter photo to the new deck before routing on, and survives an upload failure', async () => {
    m.createPresentation.mockResolvedValue({ id: 'abc' })
    m.uploadPortrait.mockResolvedValueOnce({})
    const first = await mountView()
    await typeTopic(first.wrapper)
    const file = await addPhoto(first.wrapper)
    await submit(first.wrapper)
    expect(m.uploadPortrait).toHaveBeenCalledWith('abc', file)
    expect(first.router.currentRoute.value.name).toBe('create')

    m.uploadPortrait.mockRejectedValueOnce(new Error('boom'))
    const second = await mountView()
    await typeTopic(second.wrapper)
    await addPhoto(second.wrapper)
    await submit(second.wrapper)
    expect(second.router.currentRoute.value.name).toBe('create')
  })

  it('names the voice in the Presenter step summary: the default, then the one picked', async () => {
    const { wrapper } = await mountView()
    await typeTopic(wrapper)
    await goTo(wrapper, 'presenter')
    await flushPromises()
    expect(wrapper.get('[data-testid="step-presenter"]').text()).toContain('Kore ·')
    await wrapper.get('[data-testid="voice-trigger"]').trigger('click')
    await flushPromises()
    document.body.querySelector<HTMLElement>('[data-testid="voice-Puck"]')!.click()
    await flushPromises()
    expect(wrapper.get('[data-testid="step-presenter"]').text()).toContain('Puck ·')
    expect(wrapper.get('[data-testid="step-presenter"]').text()).not.toContain('Kore')
  })

  it('keeps the voice picked on the Presenter step on the new deck; the default voice is not sent', async () => {
    m.createPresentation.mockResolvedValue({ id: 'abc' })
    const first = await mountView()
    await typeTopic(first.wrapper)
    await goTo(first.wrapper, 'presenter')
    await first.wrapper.get('[data-testid="voice-trigger"]').trigger('click')
    await flushPromises()
    document.body.querySelector<HTMLElement>('[data-testid="voice-Puck"]')!.click()
    await flushPromises()
    await submit(first.wrapper)
    expect(m.setDeckVoice).toHaveBeenCalledWith('abc', 'Puck')

    m.setDeckVoice.mockClear()
    const second = await mountView()
    await typeTopic(second.wrapper)
    await submit(second.wrapper)
    expect(m.setDeckVoice).not.toHaveBeenCalled()
    expect(second.router.currentRoute.value.name).toBe('create')
  })

  it('renders no mode switch, creates a standard presentation and routes to the outline, without file calls', async () => {
    m.createPresentation.mockResolvedValue({ id: 'abc' })
    const { wrapper, router } = await mountView()
    expect(wrapper.text()).not.toMatch(/smart/i)
    await typeTopic(wrapper)
    await wrapper.get('[data-testid="duration-10"]').trigger('click')
    await submit(wrapper)
    expect(m.uploadFiles).not.toHaveBeenCalled()
    expect(m.decomposeFiles).not.toHaveBeenCalled()
    expect(m.createPresentation).toHaveBeenCalledWith(
      expect.objectContaining({ content: 'Quarterly review', n_slides: 10, file_paths: [], generation_mode: 'standard', tone: 'default', verbosity: 'standard' }),
    )
    expect(router.currentRoute.value.fullPath).toBe('/p/abc/create/outline?template=c1')
  })

  it('animate is on by default and is handed to the editor as a one-shot flag; off hands nothing', async () => {
    m.createPresentation.mockResolvedValue({ id: 'abc' })
    const on = await mountView()
    await typeTopic(on.wrapper)
    expect(on.wrapper.get('#opt-animate').attributes('aria-checked')).toBe('true')
    await submit(on.wrapper)
    expect(m.createPresentation.mock.calls[0]![0]).not.toHaveProperty('animate')
    expect(sessionStorage.getItem('slideshows.animate.abc')).toBe('1')
    expect(on.router.currentRoute.value.name).toBe('create')

    sessionStorage.clear()
    m.createPresentation.mockResolvedValue({ id: 'def' })
    const off = await mountView()
    await typeTopic(off.wrapper)
    await off.wrapper.get('#opt-animate').trigger('click')
    await submit(off.wrapper)
    expect(sessionStorage.getItem('slideshows.animate.def')).toBeNull()
  })

  it('uploads, decomposes and sends the extracted paths', async () => {
    m.uploadFiles.mockResolvedValue(['up/1'])
    m.decomposeFiles.mockResolvedValue(['/doc/1.txt'])
    m.createPresentation.mockResolvedValue({ id: 'f1' })
    const { wrapper } = await mountView()
    const file = await attach(wrapper)
    await wrapper.get('#opt-language').setValue('English')
    await submit(wrapper)
    expect(m.uploadFiles).toHaveBeenCalledWith([file])
    expect(m.decomposeFiles).toHaveBeenCalledWith(['up/1'], 'English')
    expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ file_paths: ['/doc/1.txt'], language: 'English' }))
  })

  it('processes documents in the deck language without asking for one again', async () => {
    m.uploadFiles.mockResolvedValue(['up/1'])
    m.decomposeFiles.mockResolvedValue(['/doc/1.txt'])
    m.createPresentation.mockResolvedValue({ id: 'f1' })
    const { wrapper } = await mountView()
    await attach(wrapper)
    expect(wrapper.text()).not.toContain('Documents need a language')
    await submit(wrapper)
    expect(m.decomposeFiles).toHaveBeenCalledWith(['up/1'], 'English')
    expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ language: 'English' }))
  })

  it('stays pending until navigation settles, and recovers from failures with the server message', async () => {
    let resolve!: (v: { id: string }) => void
    m.createPresentation.mockReturnValueOnce(new Promise((r) => (resolve = r)))
    const { wrapper } = await mountView()
    await typeTopic(wrapper, 'Topic')
    await submit(wrapper)
    expect(submitBtn(wrapper).attributes('disabled')).toBeDefined()
    expect(submitBtn(wrapper).text()).toContain('Working')
    expect(status(wrapper)).toContain('Preparing outline')
    // The choices are not editable while the deck is being created.
    expect(wrapper.get('[data-testid="presenter-choice-photo"]').attributes('disabled')).toBeDefined()
    resolve({ id: 'p1' })
    await flushPromises()

    m.uploadFiles.mockRejectedValue(new ApiError('Unsupported file', 422))
    const second = await mountView()
    await attach(second.wrapper)
    await second.wrapper.get('#opt-language').setValue('English')
    await submit(second.wrapper)
    expect(second.wrapper.get('[role="alert"]').text()).toContain('Unsupported file')
    expect(submitBtn(second.wrapper).attributes('disabled')).toBeUndefined()

    m.createPresentation.mockRejectedValue(new ApiError('Generation is disabled', 400))
    const third = await mountView()
    await typeTopic(third.wrapper, 'Topic')
    await submit(third.wrapper)
    expect(third.wrapper.get('[role="alert"]').text()).toContain('Generation is disabled')
  })

  describe('Create outline', () => {
    const primary = (w: W) => w.get('[data-testid="wizard-primary"]')

    it('the Topic step primary is the solid Next: Presenter, enabled with a topic and a template; it creates nothing', async () => {
      const { wrapper } = await mountView()
      expect(primary(wrapper).text()).toBe('Next: Presenter')
      expect(primary(wrapper).attributes('type')).toBe('submit')
      expect(primary(wrapper).classes().join(' ')).toContain('bg-accent')
      expect(primary(wrapper).attributes('disabled')).toBeDefined()
      await typeTopic(wrapper)
      expect(primary(wrapper).attributes('disabled')).toBeUndefined()
      await primary(wrapper).trigger('click')
      await flushPromises()
      expect(m.createPresentation).not.toHaveBeenCalled()
    })

    it('Presenter stays locked until Topic is complete; clicking it takes you to the first missing thing', async () => {
      const { wrapper } = await mountView('both', {}, '/new?start=topic')
      const presenter = () => wrapper.get('[data-testid="step-presenter"]')
      expect(presenter().attributes('data-state')).toBe('locked')
      ;(wrapper.get('#opt-language').element as HTMLElement).focus()
      await presenter().trigger('click')
      await flushPromises()
      expect(wrapper.get('h2').text()).not.toBe('Who presents?')
      expect(document.activeElement?.id).toBe('create-prompt')
      expect(status(wrapper)).toBe('Add a topic or a document · Pick a template')

      await typeTopic(wrapper)
      expect(presenter().attributes('data-state')).toBe('locked')
      await wrapper.get('[data-testid="new-template-c1"]').trigger('click')
      await flushPromises()
      expect(presenter().attributes('data-state')).toBe('available')
      await presenter().trigger('click')
      await flushPromises()
      expect(wrapper.get('h2').text()).toBe('Who presents?')
    })

    it('a document counts as a topic', async () => {
      const { wrapper } = await mountView()
      await attach(wrapper)
      expect(primary(wrapper).attributes('disabled')).toBeUndefined()
    })

    it('names what is missing in the footer, each a button that takes you there', async () => {
      const { wrapper } = await mountView('both', {}, '/new?start=topic')
      expect(primary(wrapper).attributes('disabled')).toBeDefined()
      expect(status(wrapper)).toBe('Add a topic or a document · Pick a template')
      expect(wrapper.get('[data-testid="fix-topic"]').element.tagName).toBe('BUTTON')

      // Focus is somewhere else first, so the move is visible.
      ;(wrapper.get('#opt-language').element as HTMLElement).focus()
      await wrapper.get('[data-testid="fix-topic"]').trigger('click')
      expect(document.activeElement?.id).toBe('create-prompt')

      await typeTopic(wrapper)
      expect(status(wrapper)).toBe('Pick a template')
      expect(wrapper.find('[data-testid="fix-topic"]').exists()).toBe(false)
      const scroll = vi.fn()
      ;(wrapper.get('[aria-labelledby="new-look-h"]').element as HTMLElement).scrollIntoView = scroll
      await wrapper.get('[data-testid="fix-look"]').trigger('click')
      await flushPromises()
      expect(scroll).toHaveBeenCalled()
      expect(document.activeElement).toBe(wrapper.get('[data-testid="new-template-c1"]').element)
    })

    it('with a template picked and no topic, only the topic is named', async () => {
      const { wrapper } = await mountView()
      expect(status(wrapper)).toBe('Add a topic or a document')
      await typeTopic(wrapper)
      expect(status(wrapper)).toBe('')
    })

    it('Enter in the form goes to what is missing before anything else', async () => {
      m.createPresentation.mockResolvedValue({ id: 'abc' })
      const { wrapper } = await mountView('both', {}, '/new?start=topic')
      await typeTopic(wrapper)
      ;(document.activeElement as HTMLElement | null)?.blur()
      await wrapper.get('form').trigger('submit')
      await flushPromises()
      expect(m.createPresentation).not.toHaveBeenCalled()
      expect(document.activeElement).toBe(wrapper.get('[data-testid="new-template-c1"]').element.closest('[role="radiogroup"]')?.querySelector('[role="radio"]'))
    })
  })

  describe('topic step', () => {
    it('focuses the composer on arrival', async () => {
      await mountView()
      await flushPromises()
      expect(document.activeElement?.id).toBe('create-prompt')
    })

    const ctrlEnter = (w: W) => w.get('#create-prompt').trigger('keydown', { key: 'Enter', ctrlKey: true })

    it('shows no keyboard shortcut hint in the composer', async () => {
      const { wrapper } = await mountView()
      expect(wrapper.get('[data-testid="dropzone"]').find('kbd').exists()).toBe(false)
      expect(wrapper.get('[data-testid="dropzone"]').text()).not.toContain('for next')
    })

    it('Ctrl+Enter goes on to the Presenter step when it can', async () => {
      const { wrapper } = await mountView()
      await typeTopic(wrapper)
      await ctrlEnter(wrapper)
      await flushPromises()
      expect(wrapper.get('h2').text()).toBe('Who presents?')
      expect(m.createPresentation).not.toHaveBeenCalled()
    })

    it('Cmd+Enter works too', async () => {
      const { wrapper } = await mountView()
      await typeTopic(wrapper)
      await wrapper.get('#create-prompt').trigger('keydown', { key: 'Enter', metaKey: true })
      await flushPromises()
      expect(wrapper.get('h2').text()).toBe('Who presents?')
    })

    it('Ctrl+Enter without a template focuses the template grid and creates nothing', async () => {
      const { wrapper } = await mountView('both', {}, '/new?start=topic')
      await typeTopic(wrapper)
      await ctrlEnter(wrapper)
      await flushPromises()
      expect(m.createPresentation).not.toHaveBeenCalled()
      expect(document.activeElement?.getAttribute('role')).toBe('radio')
      expect(document.activeElement?.getAttribute('data-testid')).toBe('new-template-c1')
    })

    it('Ctrl+Enter with nothing typed keeps the cursor in the composer', async () => {
      const { wrapper } = await mountView()
      ;(wrapper.get('#opt-language').element as HTMLElement).focus()
      await ctrlEnter(wrapper)
      await flushPromises()
      expect(m.createPresentation).not.toHaveBeenCalled()
      expect(document.activeElement?.id).toBe('create-prompt')
    })
  })

  describe('submit', () => {
    it('submit navigates to create outline with the template', async () => {
      m.createPresentation.mockResolvedValue({ id: 'abc' })
      const { wrapper, router } = await mountView('both', {}, '/new?template=c1')
      await typeTopic(wrapper)
      await submit(wrapper)
      expect(router.currentRoute.value.name).toBe('create')
      expect(router.currentRoute.value.params).toMatchObject({ id: 'abc', step: 'outline' })
      expect(router.currentRoute.value.query).toEqual({ template: 'c1' })
      // The deck remembers its look: the Outline step finds it even when reached without the query.
      expect(JSON.parse(localStorage.getItem('slideshows.deckLook.abc')!)).toEqual({ template: 'c1' })
      const payload = m.createPresentation.mock.calls[0][0]
      expect(payload).not.toHaveProperty('template')
      expect(payload).not.toHaveProperty('layout')
    })

    it('still submits when the look cannot be remembered', async () => {
      const setItem = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
        throw new Error('quota')
      })
      try {
        m.createPresentation.mockResolvedValue({ id: 'abc' })
        const { wrapper, router } = await mountView()
        await typeTopic(wrapper)
        await submit(wrapper)
        expect(router.currentRoute.value.name).toBe('create')
      } finally {
        setItem.mockRestore()
      }
    })
  })

  describe('draft', () => {
    it('draft survives remount, settings included', async () => {
      const first = await mountView()
      await typeTopic(first.wrapper, 'Octopuses')
      await first.wrapper.get('[data-testid="duration-custom"]').trigger('click')
      await first.wrapper.get('#opt-duration').setValue('7')
      first.wrapper.unmount()
      document.body.innerHTML = ''
      const second = await mountView()
      expect((second.wrapper.get('#create-prompt').element as HTMLTextAreaElement).value).toBe('Octopuses')
      expect(second.wrapper.get('#opt-duration').element).toHaveProperty('value', '7')
    })

    it('draft cleared after create', async () => {
      m.createPresentation.mockResolvedValue({ id: 'abc' })
      const { wrapper } = await mountView()
      await typeTopic(wrapper, 'Octopuses')
      expect(localStorage.getItem('slideshows.newDraft.v1')).toContain('Octopuses')
      await submit(wrapper)
      expect(localStorage.getItem('slideshows.newDraft.v1')).toBeNull()
    })

    it('asks to re-add documents when a restored draft had files', async () => {
      const first = await mountView()
      await attach(first.wrapper)
      expect(JSON.parse(localStorage.getItem('slideshows.newDraft.v1')!).hadFiles).toBe(true)
      first.wrapper.unmount()
      const second = await mountView()
      expect(second.wrapper.text()).toContain("Re-add your documents; files aren't kept after a reload.")
    })

    it('a failed create keeps the draft and keeps saving', async () => {
      m.createPresentation.mockRejectedValue(new ApiError('Generation is disabled', 400))
      const { wrapper } = await mountView()
      await typeTopic(wrapper, 'Octopuses')
      await submit(wrapper)
      expect(localStorage.getItem('slideshows.newDraft.v1')).toContain('Octopuses')
      await goTo(wrapper, 'topic')
      await typeTopic(wrapper, 'Squids')
      expect(localStorage.getItem('slideshows.newDraft.v1')).toContain('Squids')
    })

    it('restores a draft left in localStorage by a killed tab (sessionStorage is empty)', async () => {
      sessionStorage.clear()
      localStorage.setItem('slideshows.newDraft.v1', JSON.stringify({ prompt: 'Kraken', options: { slides: '9' }, hadFiles: true, hadPhoto: false, savedAt: Date.now() }))
      const { wrapper } = await mountView()
      expect((wrapper.get('#create-prompt').element as HTMLTextAreaElement).value).toBe('Kraken')
      expect(wrapper.get('[data-testid="duration-auto"]').attributes('aria-checked')).toBe('true')
      expect(wrapper.text()).toContain("Re-add your documents; files aren't kept after a reload.")
    })

    it('drops a draft older than two weeks', async () => {
      localStorage.setItem('slideshows.newDraft.v1', JSON.stringify({ prompt: 'Stale', options: {}, hadFiles: false, hadPhoto: false, savedAt: Date.now() - 15 * 24 * 3600 * 1000 }))
      const { wrapper } = await mountView()
      expect((wrapper.get('#create-prompt').element as HTMLTextAreaElement).value).toBe('')
    })

    it('survives unusable storage', async () => {
      localStorage.setItem('slideshows.newDraft.v1', '{not json')
      const { wrapper } = await mountView()
      expect((wrapper.get('#create-prompt').element as HTMLTextAreaElement).value).toBe('')
    })
  })

  describe('template selector', () => {
    it('has nothing chosen with no ?template, and offers no "Decide later"', async () => {
      const { wrapper } = await mountView('both', {}, '/new?start=topic')
      expect(wrapper.find('[data-testid="new-template-none"]').exists()).toBe(false)
      expect(wrapper.get('[data-testid="new-template-c1"]').attributes('aria-checked')).toBe('false')
    })

    it('preselects from ?template', async () => {
      const { wrapper } = await mountView()
      expect(wrapper.get('[data-testid="new-template-c1"]').attributes('aria-checked')).toBe('true')
      expect(wrapper.get('[data-testid="new-template-c1"]').text()).toContain('Pitch')
      expect(wrapper.get('[data-testid="step-topic"]').text()).toContain('Pitch')
    })

    it('picking a template writes ?template', async () => {
      const { wrapper, router } = await mountView('both', {}, '/new?start=topic')
      await wrapper.get('[data-testid="new-template-c1"]').trigger('click')
      await flushPromises()
      expect(router.currentRoute.value.query.template).toBe('c1')
    })

    it('explains an empty template list', async () => {
      m.listTemplates.mockResolvedValue([])
      const { wrapper } = await mountView('both', {}, '/new?start=topic')
      expect(wrapper.text()).toContain('No templates are available yet')
      expect(status(wrapper)).toContain('Pick a template')
    })

    it('blocks creating when templates fail to load, with the reason', async () => {
      m.listTemplates.mockRejectedValue(new Error('boom'))
      const { wrapper } = await mountView('both', {}, '/new?start=topic')
      expect(wrapper.text()).toContain('Templates couldn’t load')
      expect(status(wrapper)).toContain('Pick a template')
    })

    it('drops an unknown template id', async () => {
      const { wrapper, router } = await mountView('both', {}, '/new?template=zzz')
      expect(router.currentRoute.value.query.template).toBeUndefined()
      expect(wrapper.get('[data-testid="new-template-c1"]').attributes('aria-checked')).toBe('false')
    })
  })
})

describe('From PowerPoint', () => {
  const primary = (w: W) => w.get('[data-testid="wizard-primary"]')
  const previewOf = (n: number, extra: Record<string, unknown> = {}) => ({
    slide_image_urls: Array.from({ length: n }, (_, i) => `/app_data/q3/slide_${i + 1}.png`),
    pptx_url: '/app_data/q3.pptx',
    modified_pptx_url: '/app_data/q3-modified.pptx',
    fonts: { Inter: '/fonts/inter.ttf' },
    original_slide_count: null,
    ...extra,
  })
  /** Back to the start page, then the other path; a PowerPoint not yet read is uploaded there first. */
  async function switchMode(w: W, to: 'topic' | 'both' | 'content') {
    await w.get('[data-testid="wizard-change-start"]').trigger('click')
    await flushPromises()
    if (to === 'topic') await w.get('[data-testid="start-choose-topic"]').trigger('click')
    else {
      if (w.find('[data-testid="import-dropzone"]').exists()) await uploadDeck(w)
      await w.get(`[data-testid="start-mode-${to}"]`).trigger('click')
      await w.get('[data-testid="start-continue"]').trigger('click')
    }
    await flushPromises()
  }
  async function uploadDeck(w: W, name = 'Q3 Review.pptx') {
    const input = w.get('[data-testid="import-file-input"]')
    const file = new File(['x'], name)
    Object.defineProperty(input.element, 'files', { value: [file], configurable: true })
    await input.trigger('change')
    await flushPromises()
    return file
  }
  async function chooseLanguage(w: W, language = 'English') {
    await w.get('#opt-language').setValue(language)
    await flushPromises()
  }
  /** A deck uploaded, English chosen, on the Presenter step. */
  async function readyToImport(path = '/new?start=pptx&mode=both', withPhoto = true) {
    const mountedView = await mountView('both', {}, path)
    await uploadDeck(mountedView.wrapper)
    await chooseLanguage(mountedView.wrapper)
    const photo = withPhoto ? await addPhoto(mountedView.wrapper) : null
    await goTo(mountedView.wrapper, 'presenter')
    return { ...mountedView, photo }
  }

  beforeEach(() => {
    m.prepareImport.mockResolvedValue(previewOf(12))
    m.importPresentation.mockResolvedValue({ id: 'new-id' })
    m.uploadPortrait.mockResolvedValue({})
    m.startImport.mockResolvedValue({ id: 'task-1', data: { template_v2_id: 'tpl-1' } })
    m.getTask.mockResolvedValue({ id: 'task-1', status: 'completed', data: {} })
    m.getPresenterLayouts.mockResolvedValue([])
    m.deleteTemplate.mockResolvedValue(undefined)
  })

  describe('presenter slides', () => {
    const long = { elements: [{ type: 'text', text: 'one two three four five six seven' }] }
    const slide = (id: string, index: number) => ({ id, index, ui: long })
    const original = Array.from({ length: 12 }, (_, i) => slide(`s${i}`, i))

    beforeEach(() => {
      m.getPresenterLayouts.mockResolvedValue([{ id: 'p-title', archetype: 'title' }])
      m.importPresentation.mockResolvedValue({ id: 'new-id', slides: original })
      m.addPresenterSlides.mockResolvedValue({ id: 'new-id', slides: [original[0], slide('new', 1), ...original.slice(1).map((s) => ({ ...s, index: s.index + 1 }))] })
      m.generateSpeakerNotes.mockResolvedValue({})
    })

    const pickShare = async (w: W, label: string) => {
      await w.findAll('[aria-label="Presenter video count"] [role="radio"]').find((b) => b.text() === label)!.trigger('click')
      await w.get('form').trigger('submit')
      await flushPromises()
    }

    it('counts a share from the PowerPoint’s slides, inserts included', async () => {
      const { wrapper } = await readyToImport()
      await pickShare(wrapper, '30%')
      expect(m.importPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 3, presenter_avoid: [0, 1] }))
      expect(m.addPresenterSlides).toHaveBeenCalled()
    })

    it('All gives every one of the deck’s slides a presenter, next to the inserted ones too', async () => {
      const { wrapper } = await readyToImport()
      await pickShare(wrapper, 'All')
      expect(m.importPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 12, presenter_avoid: [] }))
      expect(m.addPresenterSlides).toHaveBeenCalled()
    })

    it('counts a share on a full deck, which gets no new slides', async () => {
      m.prepareImport.mockResolvedValue(previewOf(100))
      const { wrapper } = await readyToImport()
      await pickShare(wrapper, '50%')
      expect(m.startImport).not.toHaveBeenCalled()
      expect(m.importPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 50 }))
    })

    it('inserts designed slides, puts the rest in corners, writes their notes and drops the temporary template', async () => {
      const { wrapper, router } = await readyToImport()
      await wrapper.get('#opt-videos').setValue('3')
      await wrapper.get('form').trigger('submit')
      await flushPromises()
      expect(m.startImport).toHaveBeenCalledWith(expect.anything(), { name: 'Q3 Review', presenterLayouts: true, hidden: true })
      expect(m.importPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 2, presenter_avoid: [0, 1] }))
      expect(m.addPresenterSlides).toHaveBeenCalledWith('new-id', 'tpl-1', [{ layout_id: 'p-title', after: 1 }])
      expect(m.generateSpeakerNotes).toHaveBeenCalledWith('new-id', { slide_indexes: [1] })
      expect(m.deleteTemplate).toHaveBeenCalledWith('tpl-1')
      expect(router.currentRoute.value.fullPath).toBe('/p/new-id/create/preview')
    })

    it('imports with corners only when the design fails', async () => {
      m.getTask.mockResolvedValue({ id: 'task-1', status: 'error', data: {} })
      const { wrapper, router } = await readyToImport()
      await wrapper.get('#opt-videos').setValue('3')
      await wrapper.get('form').trigger('submit')
      await flushPromises()
      expect(m.importPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 3 }))
      expect(m.addPresenterSlides).not.toHaveBeenCalled()
      expect(router.currentRoute.value.name).toBe('create')
    })

    it('still opens the deck when the slides cannot be added', async () => {
      m.addPresenterSlides.mockRejectedValue(new ApiError('boom', 500))
      const { wrapper, router } = await readyToImport()
      await wrapper.get('form').trigger('submit')
      await flushPromises()
      expect(router.currentRoute.value.name).toBe('create')
    })

    it('does not create a deck, or pull the user back, after they left during the design', async () => {
      let finish!: (task: unknown) => void
      m.getTask.mockReturnValue(new Promise((r) => (finish = r)))
      const { wrapper, router } = await readyToImport()
      await wrapper.get('form').trigger('submit')
      await flushPromises()
      wrapper.unmount()
      const push = vi.spyOn(router, 'push')
      finish({ id: 'task-1', status: 'completed', data: {} })
      await flushPromises()
      expect(m.importPresentation).not.toHaveBeenCalled()
      expect(push).not.toHaveBeenCalled()
    })

    it('designs nothing for a deck with no room for another slide', async () => {
      m.prepareImport.mockResolvedValue(previewOf(100))
      const { wrapper } = await readyToImport()
      await wrapper.get('form').trigger('submit')
      await flushPromises()
      expect(m.startImport).not.toHaveBeenCalled()
      expect(m.importPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 50 }))
    })

    it('voice only designs nothing', async () => {
      const { wrapper } = await readyToImport('/new?start=pptx&mode=both', false)
      await wrapper.get('form').trigger('submit')
      await flushPromises()
      expect(m.startImport).not.toHaveBeenCalled()
      expect(m.importPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 0 }))
    })
  })

  it('bare /new opens on the upload; the topic link and each mode open their own steps', async () => {
    const { wrapper, router } = await mountView('both', {}, '/new')
    expect(wrapper.find('[data-testid="start-chooser"]').exists()).toBe(true)
    expect(wrapper.find('form#new-form').exists()).toBe(false)
    expect(wrapper.find('[data-testid="import-dropzone"]').exists()).toBe(true)

    await wrapper.get('[data-testid="start-choose-topic"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ start: 'topic' })
    expect(wrapper.find('#create-prompt').exists()).toBe(true)

    await switchMode(wrapper, 'both')
    expect(router.currentRoute.value.query).toEqual({ start: 'pptx', mode: 'both' })
    expect(wrapper.find('#create-prompt').exists()).toBe(false)

    await wrapper.get('[data-testid="wizard-change-start"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({})
    expect(wrapper.find('[data-testid="start-continue"]').exists()).toBe(true)
  })

  it('Back to the start page keeps the mode that was picked', async () => {
    const { wrapper } = await mountView('both', {}, '/new')
    await uploadDeck(wrapper)
    await wrapper.get('[data-testid="start-mode-content"]').trigger('click')
    await wrapper.get('[data-testid="start-continue"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="wizard-change-start"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="start-mode-content"]').attributes('aria-checked')).toBe('true')
  })

  it('?start=pptx without a mode is the start page', async () => {
    const { wrapper } = await mountView('both', {}, '/new?start=pptx')
    expect(wrapper.find('[data-testid="start-chooser"]').exists()).toBe(true)
  })

  it('a template in the URL skips the start choice (Templates → Use)', async () => {
    const { wrapper } = await mountView()
    expect(wrapper.find('[data-testid="start-chooser"]').exists()).toBe(false)
    expect(wrapper.find('#create-prompt').exists()).toBe(true)
  })

  it('switching modes through the start choice keeps the typed topic, the template and the uploaded deck', async () => {
    const { wrapper, router } = await mountView()
    await typeTopic(wrapper, 'Octopuses')
    await switchMode(wrapper, 'both')
    expect(router.currentRoute.value.query).toEqual({ start: 'pptx', mode: 'both' })
    expect(wrapper.findAll('[data-testid="pptx-thumbs"] img')).toHaveLength(12)

    await switchMode(wrapper, 'topic')
    expect(router.currentRoute.value.query).toEqual({ start: 'topic', template: 'c1' })
    expect((wrapper.get('#create-prompt').element as HTMLTextAreaElement).value).toBe('Octopuses')

    await switchMode(wrapper, 'both')
    expect(wrapper.findAll('[data-testid="pptx-thumbs"] img')).toHaveLength(12)
    expect(wrapper.text()).toContain('Q3 Review.pptx')
    expect(m.prepareImport).toHaveBeenCalledTimes(1)
  })

  it('hides the template grid and the language and duration section in PowerPoint mode', async () => {
    const { wrapper } = await mountView('both', {}, '/new?start=pptx&mode=both')
    await uploadDeck(wrapper)
    expect(wrapper.find('[data-testid="language-duration"]').exists()).toBe(false)
    expect(wrapper.find('[aria-labelledby="new-look-h"]').exists()).toBe(false)
    expect(wrapper.find('#create-prompt').exists()).toBe(false)
    // The step bar sums the deck up instead of a prompt and a template.
    expect(wrapper.get('[data-testid="step-topic"]').text()).toContain('Q3 Review.pptx · 12 slides')
  })

  it('shows the first-50 note', async () => {
    m.prepareImport.mockResolvedValue(previewOf(50, { original_slide_count: 70 }))
    const { wrapper } = await mountView('both', {}, '/new?start=pptx&mode=both')
    await uploadDeck(wrapper)
    const note = wrapper.get('[data-testid="pptx-limit-note"]').text()
    expect(note).toContain('50')
    expect(note).toContain('70')
  })

  it('missing fonts show a warning whose Fix applies replacements', async () => {
    m.checkFonts.mockResolvedValue([{ name: 'Brand Sans' }])
    const { wrapper } = await mountView('both', {}, '/new?start=pptx&mode=both')
    const deck = await uploadDeck(wrapper)
    const warning = wrapper.get('[data-testid="pptx-fonts-note"]')
    expect(warning.attributes('role')).toBe('note')
    expect(warning.text()).toContain('Brand Sans')
    await wrapper.get('[data-testid="pptx-fonts-fix"]').trigger('click')
    await flushPromises()
    const dialog = new DOMWrapper(document.body.querySelector('[role="dialog"]')!)
    const input = dialog.get('input[type="file"]')
    const font = new File(['f'], 'brand.ttf')
    Object.defineProperty(input.element, 'files', { value: [font], configurable: true })
    await input.trigger('change')
    await flushPromises()
    expect(dialog.text()).toContain('brand.ttf')
    await dialog.get('[data-testid="pptx-fonts-apply"]').trigger('click')
    await flushPromises()
    expect(m.prepareImport).toHaveBeenLastCalledWith(deck, [{ name: 'Brand Sans', file: font }])
    expect(wrapper.findAll('[data-testid="pptx-thumbs"] img')).toHaveLength(12)
  })

  it('Next needs a deck; the language is already set, from the locale', async () => {
    const { wrapper } = await mountView('both', {}, '/new?start=pptx&mode=both')
    expect(primary(wrapper).attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="fix-deck"]').text()).toBe('Upload a PowerPoint')
    await wrapper.get('[data-testid="fix-deck"]').trigger('click')
    await flushPromises()
    expect(document.activeElement?.getAttribute('data-testid')).toBe('import-file-input')

    await uploadDeck(wrapper)
    expect(wrapper.find('[data-testid="fix-deck"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="fix-language"]').exists()).toBe(false)
    expect((wrapper.get('#opt-language').element as HTMLSelectElement).value).toBe('English')
    expect(wrapper.text()).toContain('The speaker notes and the voice use this language')
    expect(primary(wrapper).attributes('disabled')).toBeUndefined()
  })

  it('no upload blocker while the first deck is being read', async () => {
    let finish!: (p: unknown) => void
    m.prepareImport.mockReturnValue(new Promise((r) => (finish = r)))
    const { wrapper } = await mountView('both', {}, '/new?start=pptx&mode=both')
    expect(wrapper.get('[data-testid="fix-deck"]').text()).toBe('Upload a PowerPoint')
    await uploadDeck(wrapper)
    expect(wrapper.find('[data-testid="import-dropzone"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="fix-deck"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="fix-language"]').exists()).toBe(false)
    finish(previewOf(12))
    await flushPromises()
    expect(wrapper.find('[data-testid="fix-deck"]').exists()).toBe(false)
  })

  it('Import slides creates the deck and lands on Preview', async () => {
    const { wrapper, router, photo } = await readyToImport()
    expect(primary(wrapper).text()).toBe('Import slides')
    await wrapper.get('#opt-videos').setValue('3')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(m.importPresentation).toHaveBeenCalledTimes(1)
    expect(m.importPresentation).toHaveBeenCalledWith({
      pptx_url: '/app_data/q3-modified.pptx',
      language: 'English',
      n_videos: 3,
      presenter_avoid: [],
      fonts: { Inter: '/fonts/inter.ttf' },
      title: 'Q3 Review',
      source_name: 'Q3 Review.pptx',
    })
    expect(m.uploadPortrait).toHaveBeenCalledWith('new-id', photo)
    expect(m.createPresentation).not.toHaveBeenCalled()
    expect(router.currentRoute.value.fullPath).toBe('/p/new-id/create/preview')
    // No template look, no animation flag; the draft is done.
    expect(localStorage.getItem('slideshows.deckLook.new-id')).toBeNull()
    expect(Object.keys(sessionStorage).filter((k) => k.includes('new-id'))).toEqual([])
    expect(localStorage.getItem('slideshows.newDraft.v1')).toBeNull()
  })

  it('an import starts at 50% of the PowerPoint’s slides', async () => {
    const { wrapper } = await readyToImport()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(m.importPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 6 }))
  })

  it('no photo sends 0', async () => {
    const { wrapper } = await readyToImport('/new?start=pptx&mode=both', false)
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(m.importPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 0 }))
    expect(m.uploadPortrait).not.toHaveBeenCalled()
  })

  it('a presenter count above the slide count is sent as the slide count', async () => {
    const { wrapper } = await mountView()
    await addPhoto(wrapper)
    await goTo(wrapper, 'presenter')
    await wrapper.get('#opt-videos').setValue('30')
    await goTo(wrapper, 'topic')
    await switchMode(wrapper, 'both')
    await chooseLanguage(wrapper)
    await goTo(wrapper, 'presenter')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(m.importPresentation).toHaveBeenCalledWith(expect.objectContaining({ n_videos: 12 }))
  })

  it('a failed import keeps everything and says why', async () => {
    m.importPresentation.mockRejectedValue(new ApiError('The deck could not be read', 422))
    const { wrapper, router } = await readyToImport()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('new')
    expect(wrapper.text()).toContain('The deck could not be read')
    expect(primary(wrapper).attributes('disabled')).toBeUndefined()
  })

  it('the Presenter step is locked until a PowerPoint is uploaded', async () => {
    const { wrapper } = await mountView('both', {}, '/new?start=pptx&mode=both')
    const presenter = () => wrapper.get('[data-testid="step-presenter"]')
    expect(presenter().attributes('data-state')).toBe('locked')
    await presenter().trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="presenter-choice-photo"]').exists()).toBe(false)
    await uploadDeck(wrapper)
    await chooseLanguage(wrapper)
    expect(presenter().attributes('data-state')).toBe('available')
  })

  it('asks to upload the PowerPoint again after a reload', async () => {
    const note = 'Upload your PowerPoint again; files can’t be kept across a reload.'
    const first = await mountView('both', {}, '/new?start=pptx&mode=both')
    expect(first.wrapper.text()).not.toContain(note)
    await uploadDeck(first.wrapper)
    expect(JSON.parse(localStorage.getItem('slideshows.newDraft.v1')!).hadPptx).toBe(true)
    first.wrapper.unmount()

    const second = await mountView('both', {}, '/new?start=pptx&mode=both')
    const lost = second.wrapper.get('[data-testid="pptx-lost"]')
    expect(lost.attributes('role')).toBe('note')
    expect(lost.text()).toBe(note)
    await uploadDeck(second.wrapper)
    expect(second.wrapper.find('[data-testid="pptx-lost"]').exists()).toBe(false)
    second.wrapper.unmount()

    // Topic mode never shows it; a cleared draft forgets it.
    const topic = await mountView()
    expect(topic.wrapper.find('[data-testid="pptx-lost"]').exists()).toBe(false)
    topic.wrapper.unmount()
    localStorage.removeItem('slideshows.newDraft.v1')
    const fresh = await mountView('both', {}, '/new?start=pptx&mode=both')
    expect(fresh.wrapper.find('[data-testid="pptx-lost"]').exists()).toBe(false)
  })

  it('a .pptx attached in topic mode offers to switch, moving the file over', async () => {
    const { wrapper, router } = await mountView()
    expect(wrapper.find('[data-testid="pptx-hint"]').exists()).toBe(false)
    const input = wrapper.get('[data-testid="file-input"]')
    const deck = new File(['x'], 'Q3 Review.pptx')
    Object.defineProperty(input.element, 'files', { value: [deck], configurable: true })
    await input.trigger('change')
    await flushPromises()
    const hint = wrapper.get('[data-testid="pptx-hint"]')
    expect(hint.attributes('role')).toBe('note')
    expect(hint.text()).toContain('Keep its design?')
    const button = hint.get('button')
    expect(button.text()).toBe('Start from the PowerPoint')
    expect(button.attributes('type')).toBe('button')
    await button.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({})
    expect(m.prepareImport).toHaveBeenCalledWith(deck, [])
    expect(wrapper.findAll('[data-testid="pptx-thumbs"] img')).toHaveLength(12)

    await wrapper.get('[data-testid="start-choose-topic"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="pptx-hint"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Q3 Review.pptx')
  })
})

describe('PowerPoint content only', () => {
  const PATH = '/new?start=pptx&mode=content&template=c1'
  const preview = { slide_image_urls: ['/a.png'], pptx_url: '/q3.pptx', modified_pptx_url: '/q3-m.pptx', fonts: {}, original_slide_count: 70 }
  async function upload(w: W) {
    const input = w.get('[data-testid="import-file-input"]')
    const file = new File(['x'], 'Q3 Review.pptx')
    Object.defineProperty(input.element, 'files', { value: [file], configurable: true })
    await input.trigger('change')
    await flushPromises()
    return file
  }
  async function english(w: W) {
    await w.get('#opt-language').setValue('English')
    await flushPromises()
  }

  beforeEach(() => {
    m.prepareImport.mockResolvedValue(preview)
    m.uploadFiles.mockResolvedValue(['/tmp/q3.pptx'])
    m.decomposeFiles.mockResolvedValue(['/tmp/q3.txt'])
    m.createPresentation.mockResolvedValue({ id: 'abc' })
  })

  it('shows the deck, the settings and the look, without design notes', async () => {
    const { wrapper } = await mountView('both', {}, PATH)
    await upload(wrapper)
    expect(wrapper.find('[data-testid="pptx-thumbs"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="language-duration"]').exists()).toBe(true)
    expect(wrapper.find('[aria-labelledby="new-look-h"]').exists()).toBe(true)
    // All 70 slides are read for their content: nothing is left out.
    expect(wrapper.find('[data-testid="pptx-limit-note"]').exists()).toBe(false)
  })

  it('blocks on the deck only: the language is already set', async () => {
    const { wrapper } = await mountView('both', {}, PATH)
    expect(wrapper.find('[data-testid="fix-deck"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="wizard-primary"]').attributes('disabled')).toBeDefined()
    await upload(wrapper)
    expect(wrapper.find('[data-testid="fix-deck"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="fix-language"]').exists()).toBe(false)
  })

  it('creates a standard deck from the PowerPoint as a source document and goes to the outline', async () => {
    const { wrapper, router } = await mountView('both', {}, PATH)
    const file = await upload(wrapper)
    await english(wrapper)
    await submit(wrapper)
    expect(m.uploadFiles).toHaveBeenCalledWith([file])
    expect(m.createPresentation).toHaveBeenCalledWith(
      expect.objectContaining({ content: 'Build this presentation from the content of the attached PowerPoint.', file_paths: ['/tmp/q3.txt'], generation_mode: 'standard' }),
    )
    expect(m.importPresentation).not.toHaveBeenCalled()
    expect(router.currentRoute.value.fullPath).toBe('/p/abc/create/outline?template=c1')
  })

  it('typed instructions replace the default and extra documents follow the deck', async () => {
    const { wrapper } = await mountView('both', {}, PATH)
    const file = await upload(wrapper)
    await english(wrapper)
    await typeTopic(wrapper, 'Make it for investors')
    const extra = await attach(wrapper)
    await submit(wrapper)
    expect(m.uploadFiles).toHaveBeenCalledWith([file, extra])
    expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ content: 'Make it for investors' }))
  })

  it('refuses a ninth file instead of dropping one', async () => {
    const { wrapper } = await mountView('both', {}, PATH)
    await upload(wrapper)
    await english(wrapper)
    const input = wrapper.get('[data-testid="file-input"]')
    Object.defineProperty(input.element, 'files', { value: Array.from({ length: 8 }, (_, i) => new File(['x'], `d${i}.pdf`)), configurable: true })
    await input.trigger('change')
    await flushPromises()
    expect(wrapper.get('[data-testid="fix-files"]').text()).toContain('PowerPoint counts as one')
    expect(wrapper.get('[data-testid="wizard-primary"]').attributes('disabled')).toBeDefined()
  })

  it('after a reload asks for the PowerPoint again', async () => {
    const first = await mountView('both', {}, PATH)
    await upload(first.wrapper)
    first.wrapper.unmount()
    const second = await mountView('both', {}, PATH)
    expect(second.wrapper.find('[data-testid="pptx-lost"]').exists()).toBe(true)
    expect(second.wrapper.get('[data-testid="wizard-primary"]').attributes('disabled')).toBeDefined()
  })
})

describe('PowerPoint template only', () => {
  const PATH = '/new?start=pptx&mode=template'
  const preview = { slide_image_urls: ['/a.png'], pptx_url: '/q3.pptx', modified_pptx_url: '/q3-m.pptx', fonts: {}, original_slide_count: 1 }
  async function upload(w: W) {
    const input = w.get('[data-testid="import-file-input"]')
    Object.defineProperty(input.element, 'files', { value: [new File(['x'], 'Acme.pptx')], configurable: true })
    await input.trigger('change')
    await flushPromises()
  }
  beforeEach(() => {
    m.prepareImport.mockResolvedValue(preview)
    m.startImport.mockResolvedValue({ id: 'task-1', data: { template_v2_id: 'tpl-1', hidden: true } })
    m.createPresentation.mockResolvedValue({ id: 'abc' })
  })

  it('asks for the deck and a topic, never for a template', async () => {
    const { wrapper } = await mountView('both', {}, PATH)
    expect(wrapper.find('[data-testid="fix-deck"]').exists()).toBe(true)
    await upload(wrapper)
    expect(wrapper.find('[data-testid="fix-topic"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="fix-look"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="new-template-c1"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="pptx-look"]').text()).toContain('Acme.pptx')
  })

  it('imports the PowerPoint as a hidden template and builds the deck on it', async () => {
    const { wrapper, router } = await mountView('both', {}, PATH)
    await upload(wrapper)
    await typeTopic(wrapper, 'Octopuses')
    await submit(wrapper)
    expect(m.startImport).toHaveBeenCalledWith(preview, { name: 'Acme', presenterLayouts: true, hidden: true })
    expect(m.createPresentation).toHaveBeenCalledWith(expect.objectContaining({ content: 'Octopuses', file_paths: [], generation_mode: 'standard' }))
    expect(JSON.parse(localStorage.getItem('slideshows.deckLook.abc')!)).toEqual({ template: 'tpl-1', own: true, templateTask: 'task-1' })
    expect(router.currentRoute.value.fullPath).toBe('/p/abc/create/outline?template=tpl-1')
  })

  it('does not start a second template import when creating the deck is retried', async () => {
    m.createPresentation.mockRejectedValueOnce(new ApiError('boom', 500))
    const { wrapper } = await mountView('both', {}, PATH)
    await upload(wrapper)
    await typeTopic(wrapper)
    await submit(wrapper)
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(m.createPresentation).toHaveBeenCalledTimes(2)
    expect(m.startImport).toHaveBeenCalledTimes(1)
  })
})
