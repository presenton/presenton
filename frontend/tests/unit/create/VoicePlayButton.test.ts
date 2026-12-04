import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import VoicePlayButton from '@/components/create/VoicePlayButton.vue'

const C = 2 * Math.PI * 16.5

describe('VoicePlayButton', () => {
  it('draws no progress while idle', () => {
    const w = mount(VoicePlayButton, { props: { state: 'idle' } })
    expect(w.find('[data-testid="voice-progress"]').exists()).toBe(false)
  })
  it('fills its ring with the playback progress', async () => {
    const w = mount(VoicePlayButton, { props: { state: 'playing', progress: 0.5 } })
    const ring = () => Number(w.get('[data-testid="voice-progress"]').attributes('stroke-dashoffset'))
    expect(ring()).toBeCloseTo(C / 2)
    await w.setProps({ progress: 1 })
    expect(ring()).toBeCloseTo(0)
    await w.setProps({ progress: 2 })
    expect(ring()).toBeCloseTo(0)
  })
})
