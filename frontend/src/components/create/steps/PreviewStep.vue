<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, LoaderCircle, Pencil, Play, UserRound } from 'lucide-vue-next'
import type { Presentation } from '@/api/types'
import { Button } from '@/components/ui/button'
import AiProgress from '@/components/shell/AiProgress.vue'
import GenerationMetrics from '@/components/editor/GenerationMetrics.vue'
import { hasVideoPlaceholder } from '@/components/editor/inspector/video/avatar-state'
import type { FooterAction } from '@/components/create/wizard/stepFooter'
import WizardStepFooter from '@/components/create/wizard/WizardStepFooter.vue'
import type { DeckStepKey } from '@/components/create/wizard/progress'
import { useDeckVideoSrcs } from '@/api/videos'
import { usePresentationStream } from '@/composables/usePresentationStream'
import { usePlanMotionAfterGeneration } from '@/composables/usePlanMotionAfterGeneration'
import SlideView from '@/render/SlideView.vue'
import SlideLightbox from './SlideLightbox.vue'
const { t } = useI18n()

/**
 * Step 4: watch the slides arrive (`?stream=1`), then look them over. Thumbnails open a lightbox; tuning a
 * slide is the editor's job. A deck created with "Animate slides" gets its motion planned once generation ends.
 */
const props = defineProps<{ presentation: Presentation }>()
const emit = defineEmits<{ streaming: [value: boolean] }>()

const route = useRoute()
const router = useRouter()
const id = computed(() => props.presentation.id)
/** Slides with an avatar video show its first frame; the rest show the presenter placeholder. */
const videoSrcFor = useDeckVideoSrcs(id)

// ── Live generation ──
const streamFlag = computed(() => ['1', 'true'].includes(String(route.query.stream ?? '')))
/** Briefly true on Retry, so the stream's `[id, enabled]` watcher sees a fresh start. */
const paused = ref(false)
const enabled = computed(() => streamFlag.value && !paused.value)
const { status, metrics, received } = usePresentationStream(id, enabled)
const { planning } = usePlanMotionAfterGeneration(id, status)

const streaming = computed(() => status.value === 'streaming')
// Also turns false on an error: Preview then counts as done if any slide was saved.
watch(streaming, (v) => emit('streaming', v), { immediate: true })
watch(status, (s) => {
  if (s !== 'done') return
  // Slides are in; the deck itself is refetched by the stream on completion.
  const query = { ...route.query }
  delete query.stream
  void router.replace({ query })
})
onBeforeUnmount(() => emit('streaming', false))

async function retry() {
  paused.value = true
  await nextTick()
  paused.value = false
}

// While streaming, only the slides this stream delivered count: on Regenerate the cache still holds the old
// deck's slides until the new ones replace them.
const slides = computed(() =>
  streaming.value ? props.presentation.slides.filter((s) => received.value.has(s.index)) : props.presentation.slides,
)
const total = computed(() =>
  streaming.value ? Math.max(props.presentation.n_slides ?? 0, slides.value.length) : slides.value.length,
)
const pending = computed(() => (streaming.value ? Math.max(0, total.value - slides.value.length) : 0))
const generatingLabel = computed(() =>
  slides.value.length >= total.value ? t('create.preview.finishing') : t('create.preview.generating', { current: slides.value.length + 1, total: total.value }),
)
const showMetrics = computed(() => streamFlag.value || streaming.value)

// ── Lightbox ──
const lightboxIndex = ref<number | null>(null)
let opener: HTMLElement | null = null
function openSlide(i: number, e: MouseEvent) {
  opener = e.currentTarget as HTMLElement
  lightboxIndex.value = i
}
const restoreFocus = () => opener?.focus()

// ── Footer ──
const streamError = computed(() => (status.value === 'error' ? t('create.preview.streamError') : null))
const footerStatus = computed(() => {
  if (streaming.value) return t('create.preview.footerStreaming', { label: generatingLabel.value })
  if (!slides.value.length) return status.value === 'error' ? t('create.preview.footerRetry') : t('create.preview.footerNoSlides')
  const n = slides.value.length
  return t('create.preview.footerReady', { count: n }, n)
})
/** Why Skip to Export is safe: narration can be added later (the editor has the same narration and presenter tools). */
const canContinue = computed(() => !streaming.value && slides.value.length > 0)

/** Leaves Preview: the stream flag belongs to this step only. */
function go(step: DeckStepKey) {
  const query = { ...route.query }
  delete query.stream
  void router.push({ name: 'create', params: { id: id.value, step }, query })
}
// Secondary actions: buttons beside the primary on wide screens, the More menu on phones. Narration is recommended: one
// primary, and Export stays a quiet text link past it.
const actions = computed<FooterAction[]>(() => [
  { key: 'present', label: t('create.actions.present'), icon: Play, to: { name: 'present', params: { id: id.value } }, disabled: streaming.value },
  { key: 'edit', label: t('create.actions.editSlides'), icon: Pencil, variant: 'outline', onSelect: editSlides, disabled: streaming.value },
  { key: 'skip', label: t('create.skipToExport'), link: true, testid: 'skip-to-export', onSelect: () => go('export'), disabled: !canContinue.value },
])
function editSlides() {
  void router.push({ name: 'editor', params: { id: id.value } })
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <GenerationMetrics v-if="showMetrics" :metrics="metrics" :status="status" :slide-count="slides.length" />
    <Transition name="step-panel">
      <AiProgress
        v-if="planning"
        class="mx-auto w-full max-w-[520px]"
        :stage="t('create.preview.planning')"
        :label="t('create.preview.motionLabel')"
        :expected-ms="60_000"
      />
    </Transition>

    <ol class="grid list-none grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-4 max-[520px]:grid-cols-2 max-[520px]:gap-2.5" data-testid="preview-grid">
      <li v-for="(slide, i) in slides" :key="slide.id ?? `slide-${i}`" class="flex min-w-0 flex-col gap-1.5">
        <button
          type="button"
          class="group relative block overflow-hidden rounded-[9px] border border-ov/[0.07] bg-sx-101416 p-0 text-left transition-colors duration-200 hover:border-lx-7f9fab focus-visible:outline-2 focus-visible:outline-offset-3 focus-visible:outline-accent"
          :aria-label="t('create.preview.openSlide', { n: i + 1 })"
          @click="openSlide(i, $event)"
        >
          <SlideView
            :slide="slide"
            :theme="presentation.theme"
            :fonts="presentation.fonts"
            :video-src="videoSrcFor(slide.id)"
            fit="width"
            lazy
            class="pointer-events-none overflow-hidden"
          />
          <span
            v-if="hasVideoPlaceholder(slide)"
            class="absolute top-2 right-2 inline-flex items-center gap-1 rounded-full bg-sx-0c1114d9 px-2 py-0.5 text-[12px] font-medium text-tx-d4dee3 backdrop-blur-sm"
            data-testid="presenter-marker"
          >
            <UserRound class="size-3" aria-hidden="true" />{{ t('create.preview.presenterMarker') }}
          </span>
        </button>
        <span class="px-0.5 text-[12px] text-tx-899296 tabular-nums" aria-hidden="true">{{ String(i + 1).padStart(2, '0') }}</span>
      </li>
      <li v-for="n in pending" :key="`pending-${n}`" class="flex flex-col gap-1.5" aria-hidden="true">
        <div class="skeleton-shimmer aspect-video rounded-[9px]" data-testid="preview-skeleton" />
        <span class="px-0.5 text-[12px] text-tx-7b878d tabular-nums">{{ String(slides.length + n).padStart(2, '0') }}</span>
      </li>
    </ol>
    <p v-if="canContinue" class="text-[12px] leading-[1.6] text-tx-a9b8c0" data-testid="skip-reason">{{ t('create.narration.skipReason') }}</p>
  </div>

  <SlideLightbox
    v-model:index="lightboxIndex"
    :slides="slides"
    :theme="presentation.theme"
    :fonts="presentation.fonts"
    :video-src-for="videoSrcFor"
    :title="presentation.title?.trim() || 'Presentation'"
    @closed="restoreFocus"
  />

  <!-- Leaving mid-generation aborts the stream and loses the deck: Back, Present and Edit wait (the status says why). -->
  <WizardStepFooter :status="footerStatus" :error="streamError" :busy="streaming" :back-disabled="streaming" :actions="actions" @retry="retry">
    <template #primary>
      <Button type="button" data-testid="continue-narration" :disabled="!canContinue" @click="go('avatar')">
        <LoaderCircle v-if="streaming" class="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
        {{ t('create.preview.continueToNarration') }}<ArrowRight v-if="!streaming" class="size-4" aria-hidden="true" />
      </Button>
    </template>
  </WizardStepFooter>
</template>
