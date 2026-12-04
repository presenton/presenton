import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h, ref } from 'vue'
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { useDeckNarration, type DeckNarration } from '@/components/editor/inspector/narration/useDeckNarration'

const m = vi.hoisted(() => ({
  listTtsLanguages: vi.fn(),
  getTtsStatus: vi.fn(),
  generateTtsAsync: vi.fn(),
  getTask: vi.fn(),
  success: vi.fn(),
  warning: vi.fn(),
}))
vi.mock('@/api/tts', async (orig) => ({
  ...(await orig<typeof import('@/api/tts')>()),
  listTtsLanguages: m.listTtsLanguages,
  getTtsStatus: m.getTtsStatus,
  generateTtsAsync: m.generateTtsAsync,
}))
vi.mock('@/api/tasks', () => ({ getTask: m.getTask }))
vi.mock('@/components/ui/sonner', () => ({ toast: { success: m.success, warning: m.warning, error: vi.fn() } }))

const presentation = {
  id: 'p1',
  language: 'English',
  slides: [
    { id: 's0', index: 0, speaker_note: 'One', ui: {} },
    { id: 's1', index: 1, speaker_note: 'Two', ui: {} },
  ],
}

function setup() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  let narration!: DeckNarration
  mount(
    defineComponent({
      setup() {
        narration = useDeckNarration(ref('p1'), ref(presentation) as never)
        return () => h('div')
      },
    }),
    { global: { plugins: [[VueQueryPlugin, { queryClient }]] } },
  )
  return { narration: () => narration }
}

beforeEach(() => {
  Object.values(m).forEach((f) => f.mockReset())
  sessionStorage.clear()
  localStorage.clear()
  m.listTtsLanguages.mockResolvedValue([{ code: 'en', name: 'English' }])
  m.getTtsStatus.mockResolvedValue({ presentation_id: 'p1', language: 'en', audios: [] })
  m.generateTtsAsync.mockResolvedValue({ id: 't1', status: 'pending' })
})

describe('useDeckNarration TTS task', () => {
  it('a run that completes with unread slides warns and remembers them, instead of saying ready', async () => {
    m.getTask.mockResolvedValue({
      id: 't1',
      status: 'completed',
      data: { completed_slides: 2, total_slides: 2, failed_slide_indexes: [1] },
    })
    const t = setup()
    await flushPromises()
    t.narration().generateAll()
    await vi.waitFor(() => expect(m.warning).toHaveBeenCalled())
    expect(m.success).not.toHaveBeenCalled()
    expect(t.narration().lastFailed.value).toEqual([1])
    expect(t.narration().running.value).toBe(false)
  })

  it('a full run says ready and has no failed slides', async () => {
    m.getTask.mockResolvedValue({ id: 't1', status: 'completed', data: { completed_slides: 2, total_slides: 2, failed_slide_indexes: [] } })
    const t = setup()
    await flushPromises()
    t.narration().generateAll()
    await vi.waitFor(() => expect(m.success).toHaveBeenCalled())
    expect(m.warning).not.toHaveBeenCalled()
    expect(t.narration().lastFailed.value).toEqual([])
  })
})
