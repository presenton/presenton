<script setup lang="ts">
import { useQueryClient } from '@tanstack/vue-query'
import { isTemplateHidden, saveTemplate, templatesKey } from '@/api/templates'
import { readDeckLook } from '@/composables/useDeckLook'
import { describeError } from '@/components/create/wizard/errorCopy'
import { useI18n } from 'vue-i18n'
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { AlertTriangle, Library, Pencil, Play } from 'lucide-vue-next'
import type { Presentation } from '@/api/types'
import { Button } from '@/components/ui/button'
import ExportOptions from '@/components/editor/export/ExportOptions.vue'
import WizardStepFooter from '@/components/create/wizard/WizardStepFooter.vue'
import type { DeckProgress } from '@/components/create/wizard/progress'
const { t } = useI18n()

/**
 * Step 6: the export card on the page. Its own button is the action, so the footer only goes Back. Export is
 * never blocked by missing narration or presenter videos: it says what is missing and links back to Narration.
 */
const props = defineProps<{ presentation: Presentation; progress: DeckProgress }>()

const route = useRoute()
const id = computed(() => props.presentation.id)
const heading = computed(() =>
  t('create.export.heading', { title: props.presentation.title?.trim() || t('create.export.headingFallback'), count: props.presentation.slides.length }, props.presentation.slides.length),
)
/** e.g. "1 presenter slide has no video · 1 slide has no narration"; empty when nothing is missing. */
const gaps = computed(() => {
  const { presenterVideos, narration } = props.progress.missing
  return [
    presenterVideos > 0 && t('create.export.presenterSlidesNoVideo', { count: presenterVideos }, presenterVideos),
    narration > 0 && t('create.export.slidesNoNarration', { count: narration }, narration),
  ]
    .filter(Boolean)
    .join(' · ')
})
const videoNote = computed(() =>
  gaps.value ? t('create.export.videoNote', { gaps: gaps.value }) : undefined,
)
/** The Narration step, keeping the rest of the query (template). */
const narrationTo = computed(() => {
  const query = { ...route.query }
  delete query.stream
  return { name: 'create', params: { id: id.value, step: 'avatar' }, query }
})

// A deck made on its own PowerPoint's template can keep that template for later decks.
const ownTemplate = computed(() => {
  const record = readDeckLook(id.value)
  return record?.own ? record.template : null
})
const lookState = ref<'none' | 'hidden' | 'saving' | 'saved'>('none')
const lookError = ref('')
const queryClient = useQueryClient()
watch(
  ownTemplate,
  async (template) => {
    lookState.value = 'none'
    if (!template) return
    try {
      if (await isTemplateHidden(template)) lookState.value = 'hidden'
    } catch {
      // The template is gone: nothing to offer.
    }
  },
  { immediate: true },
)
async function saveLook() {
  const template = ownTemplate.value
  if (!template) return
  lookState.value = 'saving'
  lookError.value = ''
  try {
    await saveTemplate(template)
    lookState.value = 'saved'
    void queryClient.invalidateQueries({ queryKey: templatesKey })
  } catch (e) {
    lookState.value = 'hidden'
    lookError.value = describeError(t('create.export.saveLookFailed'), e, t('create.export.saveLookRetry'))
  }
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <p class="min-w-0 truncate text-[13px] font-medium text-tx-d4dee3" data-testid="export-heading">{{ heading }}</p>
    <p
      v-if="gaps"
      role="status"
      data-testid="export-gaps"
      class="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-card border border-lx-e8c9a233 bg-sx-e8c9a210 px-3.5 py-2.5 text-[12px] text-tx-e9d6bb"
    >
      <AlertTriangle class="size-4 flex-none" aria-hidden="true" />
      <span>{{ t('create.export.gapsLine', { gaps }) }}</span>
      <RouterLink :to="narrationTo" data-testid="export-gaps-link" class="underline decoration-tx-e9d6bb66 underline-offset-[3px] hover:text-strong max-[559px]:inline-flex max-[559px]:min-h-11 max-[559px]:items-center">{{ t('create.export.goToNarration') }}</RouterLink>
      <span class="text-tx-c9b99f">{{ t('create.export.canExportNow') }}</span>
    </p>
    <section class="rounded-card border border-ov/[0.06] bg-ov/[0.015] p-4">
      <ExportOptions :presentation-id="id" :presentation="presentation" :video-note="videoNote" />
    </section>
    <div v-if="lookState !== 'none'" class="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-tx-9aabb4">
      <span v-if="lookState === 'saved'" role="status" data-testid="look-saved">{{ t('create.export.lookSaved') }}</span>
      <template v-else>
        <span>{{ t('create.export.lookNote') }}</span>
        <Button type="button" variant="outline" size="sm" class="max-[559px]:h-11" data-testid="save-look" :disabled="lookState === 'saving'" @click="saveLook">{{ t('create.export.saveLook') }}</Button>
      </template>
      <span v-if="lookError" role="alert" class="text-danger-text">{{ lookError }}</span>
    </div>
    <!-- Where to go next: reachable, but quieter than the export card. -->
    <nav :aria-label="t('create.export.afterExporting')" class="flex flex-wrap items-center gap-x-1 gap-y-1 text-[12px]" data-testid="export-links">
      <Button as-child variant="ghost" size="sm" class="max-[559px]:h-11">
        <RouterLink :to="{ name: 'present', params: { id } }"><Play class="size-4" aria-hidden="true" />{{ t('create.actions.present') }}</RouterLink>
      </Button>
      <Button as-child variant="ghost" size="sm" class="max-[559px]:h-11">
        <RouterLink :to="{ name: 'editor', params: { id } }"><Pencil class="size-4" aria-hidden="true" />{{ t('create.actions.openInEditor') }}</RouterLink>
      </Button>
      <Button as-child variant="ghost" size="sm" class="max-[559px]:h-11">
        <RouterLink :to="{ name: 'library' }"><Library class="size-4" aria-hidden="true" />{{ t('create.actions.backToLibrary') }}</RouterLink>
      </Button>
    </nav>
  </div>

  <WizardStepFooter />
</template>
