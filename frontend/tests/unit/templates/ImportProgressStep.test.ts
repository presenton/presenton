import { afterEach, describe, expect, it } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import ImportProgressStep from '@/components/templates/import/ImportProgressStep.vue'
import type { ImportProgress, PresenterLayoutProgress, PresenterPhase } from '@/api/templateImport'

type Phase = NonNullable<PresenterPhase>

const phase = (status: Phase['status'], layouts: PresenterLayoutProgress['status'][]): Phase => ({
  status,
  total: layouts.length,
  kept: layouts.filter((s) => s === 'kept').length,
  layouts: layouts.map((s) => ({ status: s, previewUrl: s === 'kept' ? '/app_data/p.png' : null })),
})

const progress = (presenter: PresenterPhase, done = 2): ImportProgress => ({
  templateId: null,
  name: 'deck',
  thumbnail: null,
  done,
  total: 2,
  slides: Array.from({ length: 2 }, (_, i) => (i < done ? 'completed' : 'pending')),
  presenter,
})

let wrapper: VueWrapper | null = null
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
})

function mountStep(presenter: PresenterPhase, status: 'generating' | 'error' = 'generating') {
  wrapper = mount(ImportProgressStep, {
    props: { progress: progress(presenter), slides: ['/s1.png', '/s2.png'], status },
  })
  return wrapper
}

const presenterTiles = (w: VueWrapper) => w.findAll('[data-testid="import-presenter-tile"]')

describe('ImportProgressStep presenter phase', () => {
  it('says the presenter slides are being planned while the planner runs', () => {
    const w = mountStep(phase('pending', []))
    expect(w.text()).toContain('Planning presenter slides')
    expect(w.text()).not.toContain('Saving the template')
  })

  it('still says saving once the presenter phase has ended', () => {
    const w = mountStep(phase('done', ['kept']))
    expect(w.text()).toContain('Saving the template')
  })

  it('gives presenter tiles a screen-reader label', () => {
    const w = mountStep(phase('running', ['kept', 'pending']))
    const labels = presenterTiles(w).map((tile) => tile.find('.sr-only').text())
    expect(labels).toEqual(['Presenter slide 1 ready', 'Presenter slide 2 in progress'])
  })

  it('shows a dropped index again when the phase restarts', async () => {
    const w = mountStep(phase('running', ['dropped', 'pending']))
    await presenterTiles(w)[0]!.trigger('transitionend')
    expect(presenterTiles(w)).toHaveLength(1)

    // retry: the phase starts over (planning), then reports a fresh layouts list
    await w.setProps({ progress: progress(phase('pending', [])) })
    await w.setProps({ progress: progress(phase('running', ['pending', 'pending'])) })
    expect(presenterTiles(w)).toHaveLength(2)
  })

  it('shows a dropped index again after a retry from the error state', async () => {
    const w = mountStep(phase('running', ['dropped', 'pending']))
    await presenterTiles(w)[0]!.trigger('transitionend')
    await w.setProps({ status: 'error' })
    await w.setProps({ status: 'generating', progress: progress(phase('running', ['pending', 'pending'])) })
    expect(presenterTiles(w)).toHaveLength(2)
  })
})
