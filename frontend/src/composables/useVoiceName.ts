import { computed, toValue, type ComputedRef, type MaybeRefOrGetter } from 'vue'
import { useQuery } from '@tanstack/vue-query'
import { listTtsVoices } from '@/api/tts'

/**
 * The name of a narration voice for summaries: the chosen one, or the speech model's default when `voice` is empty.
 * `''` while the voice list loads, or when the model has no voices to pick from (nothing to name).
 * Shares the voice picker's query, so nothing is fetched twice.
 */
export function useVoiceName(voice: MaybeRefOrGetter<string | null | undefined>): ComputedRef<string> {
  const catalog = useQuery({ queryKey: ['tts-voices'], queryFn: listTtsVoices, staleTime: Infinity, retry: 1 })
  return computed(() => {
    const data = catalog.data.value
    if (!data?.voices?.length) return ''
    const id = toValue(voice) || data.default || ''
    return data.voices.some((v) => v.id === id) ? id : data.default || ''
  })
}
