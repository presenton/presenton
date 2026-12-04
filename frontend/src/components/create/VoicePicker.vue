<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery } from '@tanstack/vue-query'
import { Check, Loader2, Pause, Play } from 'lucide-vue-next'
import { listTtsVoices, voiceSampleUrl, type TtsVoice } from '@/api/tts'
import { rovingKeydown, rovingTab } from '@/lib/roving'

/**
 * The narration voice of a new deck, with a short sample of each (in Italian, made once by the server on the first play).
 * `''` is the provider's default voice. Hidden when the speech model has no list we know (nothing to pick).
 */
const props = defineProps<{ disabled?: boolean }>()
const voice = defineModel<string>({ required: true })
const { t, te } = useI18n()

const catalog = useQuery({ queryKey: ['tts-voices'], queryFn: listTtsVoices, staleTime: Infinity, retry: 1 })
const voices = computed<TtsVoice[]>(() => catalog.data.value?.voices ?? [])
const selected = computed(() => voice.value || catalog.data.value?.default || '')

// A voice restored from a draft that this model doesn't have goes back to the default.
watch(
  voices,
  (list) => {
    if (list.length && voice.value && !list.some((v) => v.id === voice.value)) voice.value = ''
  },
  { immediate: true },
)

type Filter = 'all' | 'female' | 'male'
const filter = ref<Filter>('all')
const shown = computed(() => (filter.value === 'all' ? voices.value : voices.value.filter((v) => v.gender === filter.value)))
const checkedIndex = computed(() => shown.value.findIndex((v) => v.id === selected.value))

function choose(id: string) {
  voice.value = id === catalog.data.value?.default ? '' : id
}
const styleLabel = (style: string) => (te(`create.voice.styles.${style}`) ? t(`create.voice.styles.${style}`) : style)

// One player for every sample: starting one stops the other.
const playing = ref('')
const loading = ref('')
const failed = ref('')
let audio: HTMLAudioElement | null = null
function stop() {
  audio?.pause()
  audio = null
  playing.value = ''
  loading.value = ''
}
function toggle(id: string) {
  if (playing.value === id || loading.value === id) return stop()
  stop()
  failed.value = ''
  const player = new Audio(voiceSampleUrl(id))
  audio = player
  loading.value = id
  player.addEventListener('playing', () => {
    if (audio !== player) return
    loading.value = ''
    playing.value = id
  })
  player.addEventListener('ended', () => audio === player && stop())
  player.addEventListener('error', () => {
    if (audio !== player) return
    stop()
    failed.value = id
  })
  player.play().catch(() => {
    if (audio !== player) return
    stop()
    failed.value = id
  })
}
onBeforeUnmount(stop)

/** The grid's columns, for Up/Down: three, two on narrow screens (see the template's breakpoint). */
const columns = () => (window.matchMedia?.('(max-width: 640px)').matches ? 2 : 3)

const filters: Filter[] = ['all', 'female', 'male']
const chip = 'rounded-full px-2.5 py-1 text-[11.5px] transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent'
</script>

<template>
  <section v-if="voices.length" class="flex flex-col gap-2.5" data-testid="voice-picker">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex flex-col">
        <span class="text-[13px] font-semibold text-tx-eef4f7">{{ t('create.voice.title') }}</span>
        <span class="text-[12px] text-tx-9aabb4">{{ t('create.voice.hint') }}</span>
      </div>
      <div class="flex gap-1" role="group" :aria-label="t('create.voice.filter')">
        <button
          v-for="f in filters"
          :key="f"
          type="button"
          :aria-pressed="filter === f"
          :data-testid="`voice-filter-${f}`"
          :class="[chip, filter === f ? 'bg-sx-bee3f31a text-accent' : 'text-tx-9aabb4 hover:text-tx-eef4f7']"
          @click="filter = f"
        >
          {{ t(`create.voice.filters.${f}`) }}
        </button>
      </div>
    </div>

    <div
      role="radiogroup"
      :aria-label="t('create.voice.title')"
      class="grid max-h-[232px] grid-cols-3 gap-2 overflow-y-auto p-0.5 max-[640px]:grid-cols-2"
      @keydown="rovingKeydown($event, columns())"
    >
      <div
        v-for="(v, i) in shown"
        :key="v.id"
        :class="[
          'flex items-center gap-1 rounded-[10px] border pr-1 transition-[border-color,background] duration-200',
          v.id === selected ? 'border-accent bg-sx-bee3f30d' : 'border-ov/[0.07] bg-ov/[0.02] hover:border-ov/[0.16]',
        ]"
      >
        <button
          type="button"
          role="radio"
          :aria-checked="v.id === selected"
          :tabindex="rovingTab(i, checkedIndex)"
          :disabled="props.disabled"
          :data-testid="`voice-${v.id}`"
          class="flex min-w-0 flex-1 items-center gap-2 rounded-[10px] py-2 pl-3 text-left disabled:opacity-40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          @click="choose(v.id)"
        >
          <span class="flex min-w-0 flex-col">
            <span class="truncate text-[12.5px] font-semibold text-tx-eef4f7">{{ v.id }}</span>
            <span class="truncate text-[11px] text-tx-9aabb4">{{ t(`create.voice.genders.${v.gender}`) }} · {{ styleLabel(v.style) }}</span>
          </span>
          <Check v-if="v.id === selected" class="ml-auto size-3.5 flex-none text-accent" aria-hidden="true" />
        </button>
        <button
          type="button"
          tabindex="0"
          :aria-label="t(playing === v.id ? 'create.voice.stop' : 'create.voice.play', { voice: v.id })"
          :title="failed === v.id ? t('create.voice.sampleFailed') : t('create.voice.play', { voice: v.id })"
          :data-testid="`voice-play-${v.id}`"
          :class="[
            'grid size-7 flex-none place-items-center rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-accent',
            failed === v.id ? 'text-tx-e8a2a2' : 'text-accent hover:bg-sx-bee3f31a',
          ]"
          @click="toggle(v.id)"
        >
          <Loader2 v-if="loading === v.id" class="size-3.5 animate-spin" aria-hidden="true" />
          <Pause v-else-if="playing === v.id" class="size-3.5" aria-hidden="true" />
          <Play v-else class="size-3.5" aria-hidden="true" />
        </button>
      </div>
    </div>
    <p v-if="failed" role="alert" class="text-[12px] text-tx-e8a2a2">{{ t('create.voice.sampleFailed') }}</p>
  </section>
</template>
