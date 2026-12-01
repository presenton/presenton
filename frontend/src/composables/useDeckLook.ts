import { computed, ref, type Ref } from 'vue'
import { useRoute } from 'vue-router'
import type { TemplateSummary } from '@/api/templates'
import type { Presentation } from '@/api/types'
import { blockTemplateId } from '@/slide-editor/insert/templateBlocks'

/** The template a deck was created with, remembered per deck. */
export interface DeckLook {
  template: string
  /** Built from the deck's own PowerPoint: hidden, so the template list does not know it. */
  own?: boolean
  /** The `template.create` task building it. */
  templateTask?: string
}

export const deckLookKey = (presentationId: string) => `slideshows.deckLook.${presentationId}`

/** Bumped on every write, so computeds reading the record see a pick made elsewhere in the app. */
const version = ref(0)

export function readDeckLook(presentationId: string): DeckLook | null {
  void version.value
  try {
    const raw = localStorage.getItem(deckLookKey(presentationId))
    if (!raw) return null
    const v = JSON.parse(raw) as { template?: unknown; own?: unknown; templateTask?: unknown }
    if (typeof v.template !== 'string' || !v.template) return null
    return {
      template: v.template,
      ...(v.own === true && { own: true }),
      ...(typeof v.templateTask === 'string' && v.templateTask && { templateTask: v.templateTask }),
    }
  } catch {
    return null
  }
}

export function rememberDeckLook(presentationId: string, look: DeckLook) {
  try {
    localStorage.setItem(deckLookKey(presentationId), JSON.stringify(look))
  } catch {
    // Storage unavailable: the Outline step falls back to the slides' template, or asks for one.
  }
  version.value++
}

export function forgetDeckLook(presentationId: string) {
  try {
    localStorage.removeItem(deckLookKey(presentationId))
  } catch {
    // Storage unavailable: there was nothing to forget.
  }
  version.value++
}

const str = (v: unknown) => (typeof v === 'string' && v ? v : null)

/**
 * Which template generates this deck's slides: `?template=`, else the deck's remembered record (written
 * when it was created), else the template its slides were built from.
 * A candidate the loaded template list doesn't know falls through to the next, unless it is the deck's own hidden
 * template. `null` = still unknown: the
 * Outline step then asks for one.
 */
export function useDeckLook(
  id: Ref<string>,
  presentation: Ref<Presentation>,
  templates: Ref<TemplateSummary[] | undefined>,
) {
  const route = useRoute()

  const record = computed(() => readDeckLook(id.value))
  const queryTemplate = computed(() => str(route.query.template))

  const candidates = computed(() =>
    [queryTemplate.value, record.value?.template ?? null, blockTemplateId(presentation.value.slides)].filter(
      (t): t is string => !!t,
    ),
  )
  /** Until the list loads, the first candidate; then the first one the list has. */
  const templateId = computed<string | null>(() => {
    const list = templates.value
    if (!list) return candidates.value[0] ?? null
    return candidates.value.find((t) => isOwn(t) || list.some((x) => x.id === t)) ?? null
  })
  const isOwn = (template: string) => !!record.value?.own && record.value.template === template
  /** The resolved template is the deck's own hidden one. */
  const own = computed(() => !!templateId.value && isOwn(templateId.value))
  const templateTask = computed(() => (own.value ? (record.value?.templateTask ?? null) : null))

  /** Remember the resolved look in the deck's record. */
  function sync() {
    const template = templateId.value
    if (!template) return
    if (record.value?.template !== template) rememberDeckLook(id.value, { template })
  }

  /** The user picked a template for a deck that had none known. */
  function pick(template: string) {
    rememberDeckLook(id.value, { template })
  }

  /** Gives up on the deck's own template: the user picks another. */
  function drop() {
    forgetDeckLook(id.value)
  }

  return { templateId, own, templateTask, sync, pick, drop }
}
