<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { computed } from 'vue'
import { Check, Mic, UserRound } from 'lucide-vue-next'
import GenerationOptions from './GenerationOptions.vue'
import PresenterPicker from './PresenterPicker.vue'
import VoicePicker from './VoicePicker.vue'
import type { CreateOptions } from './options'
import { rovingKeydown, rovingTab } from '@/lib/roving'
import { importPresenterNote, presenterNote } from './setupSummary'
const { t } = useI18n()

/**
 * Step 2 of a new deck: the narration voice (with samples), then the digital presenter, one of the product's headline
 * features. Either a photo that becomes a
 * talking presenter on presenter slides, or no presenter at all (the deck is narrated with a voice only). Nothing is
 * rendered here: the videos are made at the Narration step. `wants` is the choice itself: it can be "presenter" before
 * a photo exists, which the parent needs to say so (step bar, footer).
 */
const props = defineProps<{ disabled?: boolean; error?: string; photoLost?: boolean; slideCount?: number }>()
const portrait = defineModel<File | null>({ required: true })
/** Only the voice and the presenter video count are edited here. */
const options = defineModel<CreateOptions>('options', { required: true })
const emit = defineEmits<{ error: [message: string] }>()
const voice = computed({
  get: () => options.value.voice,
  set: (v: string) => (options.value = { ...options.value, voice: v }),
})

// Choosing "digital presenter" before a photo exists must keep the picker open.
const wantsPresenter = defineModel<boolean>('wants', { default: false })
const withPresenter = computed(() => wantsPresenter.value || portrait.value !== null)
const note = computed(() =>
  props.slideCount === undefined
    ? presenterNote(portrait.value !== null, options.value.videos)
    : importPresenterNote(portrait.value !== null, options.value.videos, props.slideCount),
)

function chooseVoiceOnly() {
  wantsPresenter.value = false
  portrait.value = null
  emit('error', '')
}

const card =
  'group relative flex flex-1 items-start gap-3.5 rounded-card border p-4 text-left transition-[border-color,background] duration-200 disabled:opacity-40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent'
const on = 'border-accent bg-sx-bee3f30d'
const off = 'border-ov/[0.07] bg-ov/[0.02] hover:border-ov/[0.16] hover:bg-ov/[0.04]'
const iconWrap = 'grid size-10 flex-none place-items-center rounded-full bg-sx-bee3f31a text-accent'
</script>

<template>
  <div class="flex flex-col gap-5" data-testid="new-presenter-step">
    <VoicePicker v-model="voice" :disabled="disabled" />
    <div role="radiogroup" :aria-label="t('create.presenter.title')" class="flex gap-3 max-[640px]:flex-col" @keydown="rovingKeydown">
      <button type="button" role="radio" :tabindex="rovingTab(0, withPresenter ? 0 : 1)" :aria-checked="withPresenter" :disabled="disabled" data-testid="presenter-choice-photo" :class="[card, withPresenter ? on : off]" @click="wantsPresenter = true">
        <span :class="iconWrap" aria-hidden="true"><UserRound class="size-5" /></span>
        <span class="flex min-w-0 flex-1 flex-col gap-1">
          <span class="text-[13px] font-semibold text-tx-eef4f7">{{ t('create.presenter.addTitle') }}</span>
          <span class="text-[12px] leading-[1.6] text-tx-9aabb4">{{ t('create.presenter.addHint') }}</span>
        </span>
        <Check v-if="withPresenter" class="absolute top-3 right-3 size-[18px] rounded-full bg-accent p-[3px] text-accent-ink" aria-hidden="true" />
      </button>
      <button type="button" role="radio" :tabindex="rovingTab(1, withPresenter ? 0 : 1)" :aria-checked="!withPresenter" :disabled="disabled" data-testid="presenter-choice-voice" :class="[card, !withPresenter ? on : off]" @click="chooseVoiceOnly">
        <span :class="iconWrap" aria-hidden="true"><Mic class="size-5" /></span>
        <span class="flex min-w-0 flex-1 flex-col gap-1">
          <span class="text-[13px] font-semibold text-tx-eef4f7">{{ t('create.presenter.voiceTitle') }}</span>
          <span class="text-[12px] leading-[1.6] text-tx-9aabb4">{{ t('create.presenter.voiceHint') }}</span>
        </span>
        <Check v-if="!withPresenter" class="absolute top-3 right-3 size-[18px] rounded-full bg-accent p-[3px] text-accent-ink" aria-hidden="true" />
      </button>
    </div>

    <template v-if="withPresenter">
      <PresenterPicker v-model="portrait" :disabled="disabled" @error="emit('error', $event)" />
      <p v-if="error" role="alert" class="text-center text-[12px] text-tx-e8a2a2">{{ error }}</p>
      <p v-if="photoLost" role="note" class="text-center text-[12px] text-tx-a9c4d2">{{ t('create.presenter.photoAgain') }}</p>
      <GenerationOptions v-model="options" :has-photo="portrait !== null" :disabled="props.disabled" :sections="['videos']" :max-videos="slideCount" bare />
      <p v-if="note" role="note" data-testid="presenter-note" class="text-center text-[12px] text-tx-a9c4d2">{{ note }}</p>
      <p v-else role="note" data-testid="presenter-note" class="text-center text-[12px] text-tx-a9c4d2">{{ t('create.presenter.rendersLater') }}</p>
    </template>
    <p v-else role="note" data-testid="presenter-note" class="text-[12px] text-tx-a9c4d2">
      {{ t('create.presenter.voiceOnlyNote') }}
    </p>
  </div>
</template>
