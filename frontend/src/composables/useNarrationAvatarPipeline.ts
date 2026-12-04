import { computed, getCurrentScope, onScopeDispose, ref, watch, type ComputedRef, type Ref } from 'vue'
import { useQueryClient } from '@tanstack/vue-query'
import type { Presentation } from '@/api/types'
import { ApiError } from '@/api/errors'
import { ttsKeys } from '@/api/tts'
import { videoKeys } from '@/api/videos'
import type { DeckNarration } from '@/components/editor/inspector/narration/useDeckNarration'
import type { DeckAvatars } from '@/components/editor/inspector/video/useDeckAvatars'
import { isFreshVideo } from '@/components/editor/inspector/video/avatar-state'
import { i18n } from '@/i18n'

export type PipelinePhase = 'idle' | 'notes' | 'voice' | 'avatars' | 'done' | 'error'
type WorkPhase = 'notes' | 'voice' | 'avatars'

const WORK: readonly string[] = ['notes', 'voice', 'avatars']
export const pipelineKey = (presentationId: string) => `slideshows.pipeline.${presentationId}`

/** Server messages may name the video provider; the product only ever says "presenter". */
const plain = (text: string) => text.replace(/heygen('s)?( account)?/gi, 'the presenter video service')
const message = (p: WorkPhase, e: unknown) => {
  const reason = e instanceof Error ? plain(e.message).trim().replace(/[.\s]+$/, '') : ''
  return i18n.global.t('editor.pipeline.failure', { what: i18n.global.t(`editor.pipeline.failedWhat.${p}`), detail: reason ? `: ${reason}` : '' })
}

interface Stored {
  phase: WorkPhase
  startedAt: number
  /**
   * False while the request starting the phase's server task is in flight: until it answers, the
   * task's id is nowhere, so a reload can't follow it. Absent (older entries) counts as confirmed.
   */
  confirmed: boolean
}

function readStored(key: string): Stored | null {
  try {
    const raw = sessionStorage.getItem(key)
    if (!raw) return null
    const v = JSON.parse(raw) as { phase?: unknown; startedAt?: unknown; confirmed?: unknown }
    if (typeof v.phase !== 'string' || !WORK.includes(v.phase)) return null
    return {
      phase: v.phase as WorkPhase,
      startedAt: typeof v.startedAt === 'number' ? v.startedAt : Date.now(),
      confirmed: v.confirmed !== false,
    }
  } catch {
    return null
  }
}

/**
 * The wizard's one-button narration: notes for slides without any, then the voice (TTS) for slides
 * whose audio is missing or stale, then the presenter videos for placeholder slides (rendered by a paid service).
 * Client-orchestrated on top of the deck's own TTS and avatar tasks, which already resume after a
 * reload; a sessionStorage key remembers which phase the pipeline was in, so it can carry on to the
 * next one. A server task started elsewhere (the editor) is only followed, never chained.
 */
export function useNarrationAvatarPipeline(
  id: Ref<string>,
  presentation: Ref<Presentation>,
  narration: DeckNarration,
  avatars: DeckAvatars,
): {
  phase: Ref<PipelinePhase>
  failedPhase: Ref<WorkPhase | null>
  error: Ref<string | null>
  running: ComputedRef<boolean>
  plan: ComputedRef<{ notes: boolean; voice: boolean; avatars: number }>
  blocker: ComputedRef<string | null>
  /** The narration language is set and one the server offers (the blocker's first check). */
  languageOk: ComputedRef<boolean>
  start(): void
  retry(): void
  /** Redoes everything, even what is saved and current: every slide's notes, voice and presenter video. */
  regenerateAll(): void
} {
  const qc = useQueryClient()
  const key = () => pipelineKey(id.value)

  const phase = ref<PipelinePhase>('idle')
  const failedPhase = ref<WorkPhase | null>(null)
  const error = ref<string | null>(null)
  /**
   * The current phase's server task: true = started (or being followed), so the phase ends when it
   * stops running; 'armed' = a 409 said one is running but we don't see it yet, so follow it once it shows.
   */
  const waiting = ref<boolean | 'armed'>(false)
  let startedAt = 0
  /** Bumped by start/retry/dispose, so callbacks of an older run are ignored. */
  let run = 0
  /** Presenter video rendering is never started twice within one pipeline run. */
  let avatarsStarted = false
  /**
   * This run redoes saved work too (Regenerate all). Not stored: after a reload the run carries on as a
   * normal one, which still redoes everything, since new notes make the audio stale and new audio the videos.
   */
  let force = false

  function persist(p: PipelinePhase, confirmed = true) {
    try {
      if (WORK.includes(p)) sessionStorage.setItem(key(), JSON.stringify({ phase: p, startedAt, confirmed }))
      else sessionStorage.removeItem(key())
    } catch {
      // Storage unavailable: the pipeline still runs, it just won't resume after a reload.
    }
  }
  function setPhase(p: PipelinePhase, confirmed = true) {
    phase.value = p
    persist(p, confirmed)
  }
  /** The phase's server task has an id now (its own composable stored it): a reload can follow it. */
  function confirm(mine: number) {
    if (mine !== run) return
    persist(phase.value, true)
    waiting.value = true
  }
  function fail(p: WorkPhase, e: unknown) {
    waiting.value = false
    failedPhase.value = p
    error.value = typeof e === 'string' ? plain(e) : message(p, e)
    setPhase('error')
  }

  const slides = computed(() => presentation.value.slides)
  const avatarsAvailable = computed(() => avatars.videos.value?.generation_available !== false)
  const failedSlides = computed(
    () => avatars.placeholderSlides.value.filter((s) => avatars.planBySlide.value.get(s.id)?.state === 'failed').length,
  )
  /** Placeholder slides without an up-to-date avatar, or whose last generation failed. */
  const avatarsToMake = computed(
    () =>
      avatars.placeholderSlides.value.filter(
        (s) => avatars.planBySlide.value.get(s.id)?.state === 'failed' || !isFreshVideo(avatars.videoBySlide.value.get(s.id)),
      ).length,
  )
  const needsNotes = computed(() => slides.value.some((s) => !(s.speaker_note ?? '').trim()))
  const needsVoice = computed(() => narration.counts.value.missing + narration.counts.value.stale > 0)

  const plan = computed(() => {
    const notes = needsNotes.value
    return {
      notes,
      voice: notes || needsVoice.value,
      avatars: avatarsAvailable.value ? avatarsToMake.value : 0,
    }
  })

  const running = computed(
    () =>
      WORK.includes(phase.value) ||
      narration.running.value ||
      avatars.running.value ||
      Boolean(narration.generateNotes.isPending.value) ||
      Boolean(narration.startTts.isPending.value) ||
      Boolean(avatars.generate.isPending.value),
  )

  const languageOk = computed(() => {
    const lang = narration.language.value
    const list = narration.languages.value
    return Boolean(lang) && !(list?.length && !list.some((l) => l.code === lang))
  })
  const blocker = computed<string | null>(() => {
    if (!languageOk.value)
      return narration.languageUnsupported?.value
        ? i18n.global.t('editor.pipeline.languageUnsupported', { language: presentation.value.language ?? '' })
        : i18n.global.t('editor.pipeline.chooseLanguage')
    // Until the videos answer, neither the portrait nor whether HeyGen is configured is known.
    if (avatars.placeholderSlides.value.length && !avatars.videos.value) return i18n.global.t('editor.pipeline.checkingPresenter')
    if (plan.value.avatars > 0 && !avatars.videos.value?.portrait) return i18n.global.t('editor.pipeline.addPortrait')
    return null
  })

  function enter(p: WorkPhase, opts: { notesRan?: boolean } = {}) {
    const mine = run
    waiting.value = false
    if (p === 'notes') {
      if (!force && !needsNotes.value) return enter('voice')
      setPhase('notes')
      narration.generateNotes.mutate(force ? { regenerate: true } : undefined, {
        onSuccess: () => {
          if (mine === run) enter('voice', { notesRan: true })
        },
        onError: (e) => {
          if (mine === run) fail('notes', e)
        },
      })
      return
    }
    if (p === 'voice') {
      if (!force && !opts.notesRan && !needsVoice.value && !narration.running.value) return enter('avatars')
      // A TTS task is already going (started elsewhere): wait for it instead of starting another.
      if (narration.running.value) {
        setPhase('voice')
        waiting.value = true
        return
      }
      setPhase('voice', false)
      narration.startTts.mutate(
        force ? { regenerate: true } : {},
        {
          onSuccess: () => confirm(mine),
          onError: (e) => {
            if (mine === run) fail('voice', e)
          },
        },
      )
      return
    }
    // Avatars
    if (avatars.running.value) {
      setPhase('avatars')
      waiting.value = true
      return
    }
    if (avatarsStarted) return setPhase('done')
    if (force) {
      // Only what a run could render at all: presenter slides, the service set up, a portrait.
      if (!avatarsAvailable.value || !avatars.placeholderSlides.value.length || !avatars.videos.value?.portrait) return setPhase('done')
    } else if (plan.value.avatars === 0) return setPhase('done')
    const indices = avatars.eligibleSlides.value.map((s) => s.index)
    if (!indices.length) return fail('avatars', i18n.global.t('editor.pipeline.needsNarration'))
    setPhase('avatars', false)
    avatarsStarted = true
    avatars.pendingIndices.value = indices
    avatars.generate.mutate(force, {
      onSuccess: () => confirm(mine),
      onError: (e) => {
        if (mine !== run) return
        // Another run is going: useDeckAvatars follows it, and so do we.
        if (e instanceof ApiError && e.status === 409) {
          persist('avatars', true)
          waiting.value = avatars.running.value ? true : 'armed'
        } else fail('avatars', e)
      },
    })
  }

  async function afterVoice() {
    const mine = run
    // The TTS task's own refresh is fire-and-forget; the avatar step needs the new audio to pick its
    // slides, and the videos, which new audio makes stale.
    await Promise.all([
      qc.refetchQueries({ queryKey: ttsKeys.status(id.value, narration.language.value) }),
      qc.refetchQueries({ queryKey: videoKeys.all(id.value) }),
    ]).catch(() => undefined)
    if (mine !== run || phase.value !== 'voice') return
    // The task completes when some slides could not be read: that is not "done". Retry asks again
    // for the missing slides only (no `regenerate`), so the ones already recorded aren't paid twice.
    const failed = narration.lastFailed.value.length
    if (failed) return fail('voice', i18n.global.t('editor.pipeline.voiceSlidesFailed', { count: failed }, failed))
    enter('avatars')
  }

  watch(
    [phase, waiting, narration.running, avatars.running],
    () => {
      if (phase.value === 'voice' && waiting.value === true && !narration.running.value) {
        waiting.value = false
        if (narration.taskError.value) fail('voice', narration.taskError.value)
        else void afterVoice()
      } else if (phase.value === 'avatars') {
        if (waiting.value === 'armed' && avatars.running.value) waiting.value = true
        else if (waiting.value === true && !avatars.running.value) {
          waiting.value = false
          const failed = failedSlides.value
          if (avatars.taskError.value) fail('avatars', avatars.taskError.value)
          else if (failed) fail('avatars', i18n.global.t('editor.pipeline.presenterVideosFailed', { count: failed }, failed))
          else setPhase('done')
        }
      }
    },
    { immediate: true },
  )

  // A finished or failed run describes slides and a language that may be gone (Regenerate, a language
  // change): back to idle, so the step reads the deck's state again instead of the old outcome. A value
  // arriving for the first time (the saved language loading) is not a change.
  watch(
    [() => slides.value.map((s) => s.id).join('\n'), narration.language],
    ([ids, lang], [oldIds, oldLang]) => {
      const changed = (oldIds !== '' && ids !== oldIds) || (!!oldLang && lang !== oldLang)
      if (!changed || (phase.value !== 'done' && phase.value !== 'error') || running.value) return
      run++
      failedPhase.value = null
      error.value = null
      setPhase('idle')
    },
  )

  function begin(from: WorkPhase, forced = false) {
    run++
    force = forced
    failedPhase.value = null
    error.value = null
    avatarsStarted = false
    startedAt = Date.now()
    enter(from)
  }

  function start() {
    if (running.value || blocker.value) return
    begin('notes')
  }

  /** Retry is never forced: what the failed run already redid is current now, so only the rest is done again. */
  function retry() {
    const from = failedPhase.value
    if (!from || running.value || blocker.value) return
    begin(from)
  }

  function regenerateAll() {
    if (running.value || blocker.value) return
    begin('notes', true)
  }

  // Resume after a reload: follow the stored phase's task, then carry on.
  const saved = readStored(key())
  if (saved) {
    startedAt = saved.startedAt
    if (saved.phase === 'notes') {
      // Notes are a plain request, not a task: if any are still empty, ask again.
      enter('notes')
    } else {
      phase.value = saved.phase
      if (saved.phase === 'avatars') avatarsStarted = true
      const serverRunning = saved.phase === 'voice' ? narration.running.value : avatars.running.value
      // The start request was cut off by the reload: whether a task began is unknown, so don't chain on.
      if (!saved.confirmed && !serverRunning) fail(saved.phase, i18n.global.t('editor.pipeline.interrupted'))
      else waiting.value = true
    }
  }

  if (getCurrentScope()) onScopeDispose(() => run++)

  return { phase, failedPhase, error, running, plan, blocker, languageOk, start, retry, regenerateAll }
}
