<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, RotateCcw } from 'lucide-vue-next'
import type { ImportProgress } from '@/api/templateImport'
import AiProgress from '@/components/shell/AiProgress.vue'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'

/**
 * Step 4: the server builds one layout per slide. Real progress drives the bar; each slide keeps its
 * preview with a shimmer until its layout is ready. On failure: the backend's message, retry or start over.
 */
const props = defineProps<{
  progress: ImportProgress
  slides: string[]
  status: 'generating' | 'error'
  error?: string | null
  busy?: boolean
}>()
const emit = defineEmits<{ retry: []; reset: [] }>()
const { t } = useI18n()

const total = computed(() => props.progress.total || props.slides.length)
// The presenter phase (when the import has one) is the last 20% of the bar; slides are the first 80%.
const presenter = computed(() => (props.progress.presenter?.status === 'skipped' ? null : props.progress.presenter))
const settled = computed(() => presenter.value?.layouts.filter((l) => l.status !== 'pending').length ?? 0)
const presenterShare = computed(() => {
  const phase = presenter.value
  if (!phase) return 0
  if (phase.status === 'done' || phase.status === 'failed') return 1
  return phase.total ? Math.min(1, settled.value / phase.total) : 0
})
const value = computed(() => {
  const { done, total: all } = props.progress
  if (!all) return undefined
  const slideShare = done / all
  return presenter.value ? 80 * slideShare + 20 * presenterShare.value : 100 * slideShare
})
const stage = computed(() => {
  const { done, total: all } = props.progress
  if (!all) return t('templates.import.progress.starting')
  // Slides done, presenter phase planned but not started: the planner is choosing the layouts.
  if (done >= all && presenter.value?.status === 'pending') return t('templates.import.progress.presenterPlanning')
  if (done >= all && presenter.value?.status === 'running') {
    const n = presenter.value.total
    return t('templates.import.progress.presenterStage', { current: Math.min(n, settled.value + 1), total: n })
  }
  if (done >= all) return t('templates.import.progress.finishing')
  return t('templates.import.progress.stage', { current: done + 1, total: all })
})
const detail = computed(() => (total.value ? t('templates.import.progress.detail', { done: props.progress.done, total: total.value }) : ''))
// Dropped tiles fade out, then leave the grid so it doesn't keep holes.
const collapsed = reactive(new Set<number>())
// A restarted phase (a retry) brings a fresh layouts list: indexes collapsed before mean nothing now.
watch(
  () => presenter.value?.status,
  (now) => {
    if (now === 'pending') collapsed.clear()
  },
)
watch(
  () => props.status,
  (now, before) => {
    if (now === 'generating' && before === 'error') collapsed.clear()
  },
)
const presenterTiles = computed(() => {
  const phase = presenter.value
  if (!phase) return []
  const live = phase.status === 'pending' || phase.status === 'running'
  // Once the phase has ended, layouts that never got a result are gone; dropped ones fade out.
  return phase.layouts
    .map((l, index) => ({ index, src: l.previewUrl, state: l.status }))
    .filter((l) => (live || l.state !== 'pending') && !collapsed.has(l.index))
})
const tiles = computed(() =>
  Array.from({ length: total.value }, (_, i) => ({
    src: props.slides[i] ?? (i === 0 ? props.progress.thumbnail : null),
    done: props.progress.slides[i] === 'completed',
  })),
)
</script>

<template>
  <div class="anim-rise-in flex flex-col gap-5" data-testid="import-progress">
    <Alert v-if="status === 'error'" variant="destructive" class="flex items-center justify-between gap-4 py-2 text-[12px] max-[560px]:flex-col max-[560px]:items-start">
      <span>
        <strong class="font-semibold">{{ t('templates.import.progress.failed') }}.</strong>
        {{ error }}
      </span>
      <span class="flex flex-none gap-2">
        <Button variant="ghost" size="sm" :disabled="busy" @click="emit('reset')">{{ t('templates.import.progress.startOver') }}</Button>
        <Button variant="secondary" size="sm" :disabled="busy" @click="emit('retry')">
          <RotateCcw class="size-3.5" aria-hidden="true" />{{ t('templates.import.progress.retry') }}
        </Button>
      </span>
    </Alert>
    <template v-else>
      <AiProgress
        class="w-full max-w-[560px]"
        :stage="stage"
        :detail="detail"
        :value="value"
        :label="t('templates.import.progress.label')"
        :expected-ms="90_000"
      />
      <div class="-mt-2 flex items-center justify-between gap-4 max-[560px]:flex-col max-[560px]:items-start">
        <p class="text-[12px] text-tx-9aabb4">{{ t('templates.import.progress.leaveNote') }}</p>
        <Button variant="ghost" size="sm" class="flex-none" @click="emit('reset')">{{ t('templates.import.progress.importAnother') }}</Button>
      </div>
    </template>

    <ol class="grid list-none grid-cols-[repeat(auto-fill,minmax(170px,1fr))] gap-3 max-[520px]:grid-cols-2 max-[520px]:gap-2.5">
      <li v-for="(tile, i) in tiles" :key="i" class="flex min-w-0 flex-col gap-1.5">
        <div class="relative aspect-video overflow-hidden rounded-[9px] border border-ov/[0.07] bg-sx-101416">
          <img v-if="tile.src" :src="tile.src" alt="" loading="lazy" class="size-full object-contain transition-opacity duration-300" :class="!tile.done && 'opacity-60'" />
          <div v-if="!tile.done && status === 'generating'" class="skeleton-shimmer absolute inset-0" aria-hidden="true" />
          <span
            v-if="tile.done"
            data-testid="import-slide-done"
            class="anim-pop-in absolute top-2 right-2 grid size-6 place-items-center rounded-full bg-accent text-accent-ink shadow-[0_2px_8px_var(--shade-22)]"
          >
            <Check class="size-3.5" aria-hidden="true" />
          </span>
        </div>
        <span class="px-0.5 text-[12px] text-tx-899296 tabular-nums">
          <span aria-hidden="true">{{ String(i + 1).padStart(2, '0') }}</span>
          <span class="sr-only">{{ tile.done ? t('templates.import.progress.slideDone', { n: i + 1 }) : t('templates.import.progress.slidePending', { n: i + 1 }) }}</span>
        </span>
      </li>
      <li
        v-for="tile in presenterTiles"
        :key="`presenter-${tile.index}`"
        data-testid="import-presenter-tile"
        :data-state="tile.state"
        class="flex min-w-0 flex-col gap-1.5 transition-opacity duration-500"
        :class="tile.state === 'dropped' && 'pointer-events-none opacity-0'"
        :aria-hidden="tile.state === 'dropped' || undefined"
        @transitionend.self="tile.state === 'dropped' && collapsed.add(tile.index)"
      >
        <div class="relative aspect-video overflow-hidden rounded-[9px] border border-ov/[0.07] bg-sx-101416">
          <img
            v-if="tile.state === 'kept' && tile.src"
            :src="tile.src"
            alt=""
            loading="lazy"
            class="size-full object-contain"
          />
          <template v-else>
            <img src="/presenter-silhouette.png" alt="" class="size-full object-contain opacity-40" />
            <div v-if="status === 'generating' && tile.state === 'pending'" class="skeleton-shimmer absolute inset-0" aria-hidden="true" />
          </template>
          <span
            v-if="tile.state === 'kept'"
            class="anim-pop-in absolute top-2 right-2 grid size-6 place-items-center rounded-full bg-accent text-accent-ink shadow-[0_2px_8px_var(--shade-22)]"
          >
            <Check class="size-3.5" aria-hidden="true" />
          </span>
        </div>
        <span class="sr-only">{{
          tile.state === 'kept'
            ? t('templates.import.progress.presenterDone', { n: tile.index + 1 })
            : t('templates.import.progress.presenterPending', { n: tile.index + 1 })
        }}</span>
      </li>
    </ol>
  </div>
</template>
