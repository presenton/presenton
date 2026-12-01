import { MAX_SLIDES } from '@/components/create/options'

/** The middle of the default narration length (45–70 s per slide). */
export const SECONDS_PER_SLIDE = 57.5
export const MAX_DURATION_MINUTES = 95
/** The offered durations, in minutes. */
export const DURATION_PRESETS: readonly string[] = ['5', '10', '15', '30', '45', '60']

/** Digits only, no leading zeros, at most MAX_DURATION_MINUTES; '' when nothing is left. */
export function clampDuration(value: string): string {
  const digits = value.replace(/\D+/g, '').replace(/^0+/, '')
  return digits ? String(Math.min(Number(digits), MAX_DURATION_MINUTES)) : ''
}

/** How many slides fill `minutes` of narration; null ('' minutes) leaves the count to the outline. */
export function slidesForDuration(minutes: string, toc: boolean): number | null {
  if (!minutes) return null
  const slides = Math.round((Number(minutes) * 60) / SECONDS_PER_SLIDE)
  // A table of contents needs at least 3 slides.
  return Math.min(MAX_SLIDES, Math.max(toc ? 3 : 1, slides))
}
