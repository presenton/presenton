<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Label } from '@/components/ui/label'
import { rovingKeydown, rovingTab } from '@/lib/roving'
import { clampDuration, DURATION_PRESETS, MAX_DURATION_MINUTES, slidesForDuration } from '@/lib/duration'
import type { CreateOptions } from './options'
const { t } = useI18n()

/** How long the presentation should last: the slide count is estimated from it. Always visible on the Topic step. */
defineProps<{ disabled?: boolean }>()
const model = defineModel<CreateOptions>({ required: true })

const choices = computed(() => [
  { key: 'auto', label: t('create.options.auto'), minutes: '', custom: false },
  ...DURATION_PRESETS.map((m) => ({ key: m, label: m === '60' ? '1h' : `${m}m`, minutes: m, custom: false })),
  { key: 'custom', label: t('create.duration.custom'), minutes: '', custom: true },
])
const checked = computed(() => choices.value.findIndex((c) => (model.value.durationCustom ? c.custom : !c.custom && c.minutes === model.value.duration)))

function pick(minutes: string, custom: boolean) {
  model.value = { ...model.value, duration: minutes, durationCustom: custom }
}

/** A native box, written back on every keystroke: it never shows other digits than the ones used. */
function onCustom(event: Event) {
  const box = event.target as HTMLInputElement
  box.value = clampDuration(box.value)
  pick(box.value, true)
}

const estimate = computed(() => {
  const slides = slidesForDuration(model.value.duration, model.value.includeTableOfContents)
  if (slides !== null) return t('create.duration.estimate', { count: slides }, slides)
  return model.value.durationCustom ? '' : t('create.duration.auto')
})

const chip =
  'h-8 max-[559px]:h-11 max-[559px]:min-w-11 rounded-full border px-3.5 max-[559px]:px-4 text-[12px] font-medium transition-[background,border-color,color] duration-150 disabled:opacity-40'
const chipOn = 'border-accent bg-accent text-accent-ink'
const chipOff = 'border-ov/[0.08] bg-ov/[0.02] text-tx-c3d1d8 hover:border-ov/[0.16] hover:bg-ov/[0.05] hover:text-tx-eef4f7'
</script>

<template>
  <fieldset class="flex flex-col gap-2.5" data-testid="duration">
    <legend class="mb-2.5 flex w-full flex-wrap items-baseline justify-between gap-x-3">
      <span class="text-[12px] font-medium text-tx-dbe5ea">{{ t('create.duration.label') }}</span>
      <span class="text-[12px] text-tx-8e9ca4">{{ t('create.duration.hint') }}</span>
    </legend>
    <div class="flex flex-wrap items-center gap-2">
      <div class="flex flex-wrap gap-2" role="radiogroup" aria-required="true" :aria-label="t('create.duration.label')" @keydown="rovingKeydown">
        <button
          v-for="(c, i) in choices"
          :key="c.key"
          type="button"
          role="radio"
          :tabindex="rovingTab(i, checked)"
          :aria-checked="checked === i"
          :disabled="disabled"
          :class="[chip, checked === i ? chipOn : chipOff]"
          :data-testid="`duration-${c.key}`"
          @click="pick(c.minutes, c.custom)"
        >
          {{ c.label }}
        </button>
      </div>
      <span v-if="model.durationCustom" class="flex items-center gap-2">
        <input
          id="opt-duration"
          inputmode="numeric"
          class="h-8 w-[68px] rounded-button border border-transparent bg-field px-3 text-center text-[12px] text-tx-dce6ec tabular-nums transition-colors duration-200 placeholder:text-muted hover:border-ov/15 focus-visible:border-accent focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-40 max-[559px]:h-11"
          :value="model.duration"
          :disabled="disabled"
          :aria-label="t('create.duration.customAria', { max: MAX_DURATION_MINUTES })"
          placeholder="—"
          @input="onCustom"
        />
        <Label for="opt-duration" class="text-[12px] text-tx-8e9ca4">{{ t('create.duration.minutes') }}</Label>
      </span>
    </div>
    <p v-if="estimate" class="text-[12px] text-tx-8e9ca4" aria-live="polite" data-testid="duration-estimate">{{ estimate }}</p>
  </fieldset>
</template>
