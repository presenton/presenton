import { computed, reactive, type Ref } from 'vue'
import { useQuery } from '@tanstack/vue-query'
import { listTtsLanguages } from '@/api/tts'
import type { Presentation } from '@/api/types'
import { i18n } from '@/i18n'
import { defaultLanguage, isAutoLanguage, matchNarrationLanguage } from '@/lib/languages'

/** Last language chosen on any deck. */
export const TTS_LANG_KEY = 'slideshows.tts.lang'
export const ttsLangKey = (deckId: string) => `${TTS_LANG_KEY}.${deckId}`

/**
 * Module-level so every component on the page sees a change at once, keyed by deck. Storage is the
 * source of truth; this map is what makes a change reactive (and keeps it when storage is unavailable).
 */
const chosen = reactive<Record<string, string>>({})
let storageFailed = false

const read = (key: string): string => {
  try {
    return localStorage.getItem(key) ?? ''
  } catch {
    return ''
  }
}

/**
 * The one narration language of a deck, shared by the Voice tab, the video tab, the MP4 export,
 * the slide status dots and the narrated preview.
 *
 * Order: a language chosen for this deck in the editor's Voice tab; else the deck's own `language`, the one
 * chosen on the first create step (slides, notes and voice share it). A deck language the voice can't speak
 * gives '' (no silent switch to another language: the editor can still pick one). Only decks made before the
 * language was kept (empty or "Auto") fall back to the last language chosen anywhere, else to the language step 1
 * starts with (the UI locale's: Italian in the Italian UI), else English. The
 * first list entry is never used blindly (it is Italian). While the list is still loading and nothing is
 * stored the language is '' (callers treat that as "not ready").
 */
export function useTtsLanguage(deckId: Ref<string>, deck: Ref<Presentation | undefined>) {
  const { data: languages, isError } = useQuery({ queryKey: ['tts-languages'], queryFn: listTtsLanguages, staleTime: Infinity })

  const language = computed(() => {
    const id = deckId.value
    const inMemory = chosen[id] // read first: this is the dependency that a change in another component triggers
    const stored = read(ttsLangKey(id)) || (storageFailed ? inMemory : '')
    if (stored) return stored
    const list = languages.value
    if (!list && !isError.value) return ''
    const deckLanguage = deck.value?.language
    if (!isAutoLanguage(deckLanguage)) return matchNarrationLanguage(list ?? [], deckLanguage)
    const last = read(TTS_LANG_KEY)
    if (last) return last
    const fromLocale = matchNarrationLanguage(list ?? [], defaultLanguage(i18n.global.locale.value))
    if (fromLocale) return fromLocale
    return (list ?? []).find((l) => l.code.toLowerCase() === 'en')?.code ?? (list ?? []).find((l) => l.code.toLowerCase().startsWith('en'))?.code ?? 'en'
  })

  function setLanguage(code: string) {
    if (!code) return
    chosen[deckId.value] = code
    try {
      localStorage.setItem(ttsLangKey(deckId.value), code)
      localStorage.setItem(TTS_LANG_KEY, code)
    } catch {
      storageFailed = true // private mode: the choice lives for this page
    }
  }

  /** The deck's language is a real one the voice can't speak, and nothing else was chosen for the deck. */
  const unsupported = computed(() => !!languages.value && !language.value && !isAutoLanguage(deck.value?.language))

  return { language, setLanguage, unsupported }
}
