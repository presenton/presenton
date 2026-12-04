import { useQuery } from '@tanstack/vue-query'
import type { Ref } from 'vue'
import { api, unwrap } from './client'
import type { components } from './schema'
import type { AsyncTask } from './types'

/** GET .../speaker-notes/tts: every stored reading of a deck for one language, in slide order. */
export type TtsStatus = components['schemas']['SpeakerNoteAudiosResponse']
/**
 * One slide's narration. Note the spec names: `url` (audio file), `duration_seconds`,
 * `text` (the note it was recorded from). There is no stale flag here: staleness is
 * derived by comparing `text` with the slide's current speaker note.
 */
export type TtsAudio = components['schemas']['SpeakerNoteAudioResponse']
export type TtsLanguage = components['schemas']['SupportedTTSLanguageResponse']

export const ttsKeys = {
  status: (id: string, lang: string) => ['tts', id, lang] as const,
}

export function listTtsLanguages(): Promise<TtsLanguage[]> {
  return unwrap(api.GET('/api/v1/ppt/presentation/speaker-notes/tts/languages'))
}

export function getTtsStatus(id: string, language: string): Promise<TtsStatus> {
  return unwrap(
    api.GET('/api/v1/ppt/presentation/{id}/speaker-notes/tts', {
      params: { path: { id }, query: { language } },
    }),
  )
}

export function generateTtsAsync(
  id: string,
  body: { language: string; slide_indexes?: number[]; regenerate?: boolean; voice?: string },
): Promise<AsyncTask> {
  return unwrap(
    api.POST('/api/v1/ppt/presentation/{id}/speaker-notes/tts/async', {
      params: { path: { id } },
      body: body as never,
    }),
  )
}

export async function deleteTts(id: string, language?: string): Promise<void> {
  await unwrap(
    api.DELETE('/api/v1/ppt/presentation/{id}/speaker-notes/tts', {
      params: { path: { id }, query: language ? { language } : {} },
    }),
  )
}

/**
 * Same-origin path of the per-slide narration METADATA endpoint (JSON, not audio).
 * Do not use as `<audio src>`: play `audioSrc(audio)` instead, built from the
 * audio entry's `url`.
 */
export function slideAudioMetaUrl(id: string, index: number, language: string): string {
  return `/api/v1/ppt/presentation/${encodeURIComponent(id)}/speaker-notes/tts/${index}?language=${encodeURIComponent(language)}`
}

/** Make the (possibly absolute) `url` of a stored reading same-origin so it plays through the proxy. */
export function audioSrc(audio: Pick<TtsAudio, 'url'>): string {
  try {
    const u = new URL(audio.url, window.location.origin)
    return u.origin === window.location.origin ? audio.url : u.pathname + u.search
  } catch {
    return audio.url
  }
}

export function useTts(id: Ref<string>, language: Ref<string>) {
  return useQuery({
    queryKey: () => ttsKeys.status(id.value, language.value),
    queryFn: () => getTtsStatus(id.value, language.value),
    enabled: () => Boolean(id.value && language.value),
  })
}

export type TtsVoices = components['schemas']['TTSVoicesResponse']
export type TtsVoice = components['schemas']['TTSVoiceResponse']

/** The configured speech model's voices; `voices` is empty when there is nothing to pick. */
export function listTtsVoices(): Promise<TtsVoices> {
  return unwrap(api.GET('/api/v1/ppt/presentation/speaker-notes/tts/voices'))
}

/** Same-origin URL of a voice's short (Italian) sample: made on first request, then cached by the server. */
export function voiceSampleUrl(voice: string): string {
  return `/api/v1/ppt/presentation/speaker-notes/tts/voices/${encodeURIComponent(voice)}/sample`
}

export const deckVoiceKey = (id: string) => ['deck-voice', id] as const

/** The voice chosen for a deck; `voice` is null when it uses the default one. */
export function getDeckVoice(id: string): Promise<components['schemas']['DeckVoiceResponse']> {
  return unwrap(api.GET('/api/v1/ppt/presentation/{id}/narration/voice', { params: { path: { id } } }))
}

/** The voice a deck is narrated with whenever a request names none (null: the default voice). */
export function setDeckVoice(id: string, voice: string | null): Promise<components['schemas']['DeckVoiceResponse']> {
  return unwrap(
    api.PUT('/api/v1/ppt/presentation/{id}/narration/voice', {
      params: { path: { id } },
      body: { voice },
    }),
  )
}
