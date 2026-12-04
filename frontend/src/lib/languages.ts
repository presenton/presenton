/**
 * Language choices for generation, mirrored from the old app's `LanguageType`. A deck has one language, chosen once on
 * the first create step: the slides are written in it, the speaker notes are written in it and the voice speaks it.
 * There is no "Auto" choice, because a voice can't be told to speak "whatever the prompt is in".
 * Only languages the narration voice speaks are listed (the backend's `SUPPORTED_TTS_LANGUAGES`,
 * `servers/fastapi/constants/tts_languages.py`): keep the two in step.
 */

/** The old "follow the prompt" choice: only met on decks and drafts made before it was removed. */
export const AUTO_LANGUAGE = 'Auto (English)'
export const isAutoLanguage = (language: string | null | undefined) => !language?.trim() || /^auto\b/i.test(language.trim())

export const LANGUAGES: readonly string[] = [
  'English',
  'Spanish (Español)',
  'French (Français)',
  'German (Deutsch)',
  'Portuguese (Português)',
  'Italian (Italiano)',
  'Dutch (Nederlands)',
  'Polish (Polski)',
  'Romanian (Română)',
  'Czech (Čeština)',
  'Greek (Ελληνικά)',
  'Swedish (Svenska)',
  'Danish (Dansk)',
  'Norwegian (Norsk)',
  'Finnish (Suomi)',
  'Ukrainian (Українська)',
  'Russian (Русский)',
  'Turkish (Türkçe)',
  'Arabic (العربية)',
  'Hebrew (עברית)',
  'Hindi (हिन्दी)',
  'Indonesian (Bahasa Indonesia)',
  'Vietnamese (Tiếng Việt)',
  'Thai (ไทย)',
  'Japanese (日本語)',
  'Korean (한국어)',
  'Chinese (Simplified - 中文, 汉语)',
  'Chinese (Traditional - 中文, 漢語)',
]

/** The LANGUAGES label for a locale tag ("es-ES" → "Spanish (Español)"); '' when the list has none. */
export function languageForLocale(tag: string): string {
  const code = tag.trim().toLowerCase()
  if (!code) return ''
  if (code.startsWith('zh')) return /hant|tw|hk|mo/.test(code) ? 'Chinese (Traditional - 中文, 漢語)' : 'Chinese (Simplified - 中文, 汉语)'
  if (/^(fil|tl)\b/.test(code)) return 'Tagalog/Filipino (Tagalog/Filipino)'
  let name = ''
  try {
    name = new Intl.DisplayNames(['en'], { type: 'language' }).of(code.split(/[-_]/)[0]) ?? ''
  } catch {
    return ''
  }
  const wanted = name.toLowerCase()
  if (!wanted) return ''
  return LANGUAGES.find((l) => l.replace(/\s*\(.*\)\s*$/, '').toLowerCase().split('/').includes(wanted)) ?? ''
}

/**
 * The language a new deck starts with, from the user's locale. The UI only comes in English and Italian, so when the
 * browser's language is one of those the UI locale wins (it may have been switched in Settings); any other browser
 * language (Spanish, German…) is used as is when the list has it. English when nothing matches.
 */
export function defaultLanguage(uiLocale: string, browserLocales: readonly string[] = typeof navigator !== 'undefined' ? (navigator.languages ?? [navigator.language]) : []): string {
  const browser = browserLocales.find(Boolean) ?? ''
  const primary = browser.toLowerCase().split(/[-_]/)[0]
  const fromBrowser = primary === 'en' || primary === 'it' ? '' : languageForLocale(browser)
  return fromBrowser || languageForLocale(uiLocale) || 'English'
}

/** A narration language, as the TTS languages endpoint lists it. */
export interface NarrationLanguage {
  code: string
  name: string
}

/**
 * The narration language a deck language label ("Italian (Italiano)", "English", "it") is spoken in; '' when the voice
 * can't speak it (or the label is the old "Auto"). Step 1 and the wizard both use this, so they never disagree.
 */
export function matchNarrationLanguage(list: readonly NarrationLanguage[], deckLanguage: string | null | undefined): string {
  if (isAutoLanguage(deckLanguage)) return ''
  const wanted = deckLanguage!.replace(/\s*\(.*\)\s*$/, '').trim().toLowerCase()
  if (!wanted) return ''
  const parts = wanted.split('/').map((p) => p.trim())
  const hit =
    list.find((l) => parts.some((w) => l.code.toLowerCase() === w || l.name.toLowerCase() === w)) ??
    list.find((l) => parts.some((w) => l.code.toLowerCase().split('-')[0] === w))
  return hit?.code ?? ''
}
