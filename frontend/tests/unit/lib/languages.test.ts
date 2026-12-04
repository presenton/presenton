import { describe, expect, it } from 'vitest'
import { AUTO_LANGUAGE, LANGUAGES, defaultLanguage, isAutoLanguage, languageForLocale, matchNarrationLanguage } from '@/lib/languages'

const voices = [
  { code: 'it', name: 'Italian' },
  { code: 'en', name: 'English' },
  { code: 'es', name: 'Spanish' },
  { code: 'zh', name: 'Chinese' },
  { code: 'no', name: 'Norwegian' },
]

describe('languages', () => {
  it('has no Auto choice: a deck always has one real language', () => {
    expect(LANGUAGES).not.toContain(AUTO_LANGUAGE)
    expect(isAutoLanguage(AUTO_LANGUAGE)).toBe(true)
    expect(isAutoLanguage('')).toBe(true)
    expect(isAutoLanguage('English')).toBe(false)
  })

  it('maps a locale tag to a list label', () => {
    expect(languageForLocale('es-ES')).toBe('Spanish (Español)')
    expect(languageForLocale('de')).toBe('German (Deutsch)')
    expect(languageForLocale('pt-BR')).toBe('Portuguese (Português)')
    expect(languageForLocale('zh-TW')).toBe('Chinese (Traditional - 中文, 漢語)')
    expect(languageForLocale('zh-CN')).toBe('Chinese (Simplified - 中文, 汉语)')
    expect(languageForLocale('it')).toBe('Italian (Italiano)')
    expect(languageForLocale('xx')).toBe('')
  })

  it('starts from the locale: the UI locale for English and Italian browsers, else the browser language', () => {
    expect(defaultLanguage('it', ['it-IT'])).toBe('Italian (Italiano)')
    expect(defaultLanguage('it', ['en-US'])).toBe('Italian (Italiano)') // UI switched to Italian in Settings
    expect(defaultLanguage('en', ['en-GB'])).toBe('English')
    expect(defaultLanguage('en', ['es-ES', 'en'])).toBe('Spanish (Español)')
    expect(defaultLanguage('en', ['xx'])).toBe('English')
    expect(defaultLanguage('en', [])).toBe('English')
  })

  it('finds the narration language of a deck label, and none for Auto or a language the voice lacks', () => {
    expect(matchNarrationLanguage(voices, 'Italian (Italiano)')).toBe('it')
    expect(matchNarrationLanguage(voices, 'Chinese (Simplified - 中文, 汉语)')).toBe('zh')
    expect(matchNarrationLanguage(voices, 'Norwegian (Norsk)')).toBe('no')
    expect(matchNarrationLanguage(voices, 'es')).toBe('es')
    expect(matchNarrationLanguage(voices, 'Quechua (Runasimi)')).toBe('')
    expect(matchNarrationLanguage(voices, AUTO_LANGUAGE)).toBe('')
  })
})
