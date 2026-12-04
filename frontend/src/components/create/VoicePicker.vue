<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery } from '@tanstack/vue-query'
import { Check, ChevronDown, Search } from 'lucide-vue-next'
import { listTtsVoices, voiceSampleUrl, type TtsVoice } from '@/api/tts'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import VoicePlayButton from './VoicePlayButton.vue'

/**
 * The narration voice of a new deck, as a searchable dropdown: the field shows the chosen voice (with its sample), the list
 * filters by name, style or gender. Each voice has a short sample (in Italian, made once by the server on the first play).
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
const query = ref('')
const open = ref(false)
const styleLabel = (style: string) => (te(`create.voice.styles.${style}`) ? t(`create.voice.styles.${style}`) : style)
const genderLabel = (gender: string) => (te(`create.voice.genders.${gender}`) ? t(`create.voice.genders.${gender}`) : gender)
const shown = computed(() => {
  const q = query.value.trim().toLowerCase()
  return voices.value.filter(
    (v) =>
      (filter.value === 'all' || v.gender === filter.value) &&
      (!q || [v.id, styleLabel(v.style), genderLabel(v.gender), v.style].some((s) => s.toLowerCase().includes(q))),
  )
})
const current = computed(() => voices.value.find((v) => v.id === selected.value))

const uid = useId()
const listId = `voice-list-${uid}`
const listEl = ref<HTMLElement | null>(null)
watch(open, async (isOpen) => {
  if (!isOpen) return
  query.value = ''
  filter.value = 'all'
  // Bring the chosen voice into view in the list.
  await nextTick()
  listEl.value?.querySelector<HTMLElement>('[aria-selected="true"]')?.scrollIntoView?.({ block: 'nearest' })
})

/** Up/Down from the search box or inside the list move between voices; Home/End jump. */
function onListKeydown(e: KeyboardEvent) {
  const options = Array.from(listEl.value?.querySelectorAll<HTMLElement>('[role="option"]') ?? [])
  if (!options.length) return
  // From a voice's play button, count from its voice.
  const row = (document.activeElement as HTMLElement | null)?.parentElement
  const at = options.findIndex((o) => o === document.activeElement || o.parentElement === row)
  let to = -1
  if (e.key === 'ArrowDown') to = at < 0 ? 0 : Math.min(at + 1, options.length - 1)
  else if (e.key === 'ArrowUp') to = at <= 0 ? 0 : at - 1
  else if (e.key === 'Home' && at >= 0) to = 0
  else if (e.key === 'End' && at >= 0) to = options.length - 1
  else return
  e.preventDefault()
  options[to].focus()
  options[to].scrollIntoView?.({ block: 'nearest' })
}

function choose(id: string) {
  voice.value = id === catalog.data.value?.default ? '' : id
  open.value = false
}

// One player for every sample: starting one stops the other.
const playing = ref('')
const loading = ref('')
const failed = ref('')
const progress = ref(0)
let audio: HTMLAudioElement | null = null
let frame = 0
/** Follows the sample frame by frame, so the ring fills smoothly (timeupdate only fires a few times a second). */
function track() {
  if (audio && audio.duration > 0) progress.value = audio.currentTime / audio.duration
  frame = requestAnimationFrame(track)
}
function stop() {
  cancelAnimationFrame(frame)
  audio?.pause()
  audio = null
  playing.value = ''
  loading.value = ''
  progress.value = 0
}
const playState = (id: string) =>
  loading.value === id ? 'loading' : playing.value === id ? 'playing' : failed.value === id ? 'failed' : 'idle'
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
    cancelAnimationFrame(frame)
    track()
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

const filters: Filter[] = ['all', 'female', 'male']
const chip = 'rounded-full px-2.5 py-1 text-[11.5px] transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent'
</script>

<template>
  <section v-if="voices.length" class="flex flex-col gap-2.5" data-testid="voice-picker">
    <div class="flex flex-col">
      <span :id="`${listId}-label`" class="text-[13px] font-semibold text-tx-eef4f7">{{ t('create.voice.title') }}</span>
      <span class="text-[12px] text-tx-9aabb4">{{ t('create.voice.hint') }}</span>
    </div>

    <div class="flex items-center gap-2">
      <Popover v-model:open="open">
        <PopoverTrigger as-child>
          <button
            type="button"
            role="combobox"
            aria-haspopup="listbox"
            :aria-expanded="open"
            :aria-controls="open ? listId : undefined"
            :aria-labelledby="`${listId}-label`"
            :disabled="props.disabled"
            data-testid="voice-trigger"
            class="flex h-[46px] min-w-0 flex-1 items-center justify-between gap-3 rounded-[10px] border border-ov/[0.07] bg-ov/[0.02] px-3 text-left transition-colors duration-200 hover:border-ov/[0.16] focus-visible:border-accent focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-40"
          >
            <span v-if="current" class="flex min-w-0 items-baseline gap-2">
              <span class="truncate text-[13px] font-semibold text-tx-eef4f7">{{ current.id }}</span>
              <span class="truncate text-[11.5px] text-tx-9aabb4">{{ genderLabel(current.gender) }} · {{ styleLabel(current.style) }}</span>
            </span>
            <span v-else class="truncate text-[12.5px] text-muted">{{ t('create.voice.placeholder') }}</span>
            <ChevronDown class="size-4 shrink-0 text-muted transition-transform" :class="open && 'rotate-180'" aria-hidden="true" />
          </button>
        </PopoverTrigger>
        <PopoverContent align="start" class="w-[min(440px,calc(100vw-24px))] min-w-(--reka-popover-trigger-width) p-2" @keydown="onListKeydown">
          <div class="relative">
            <Search class="pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-muted" aria-hidden="true" />
            <input
              v-model="query"
              type="text"
              autocomplete="off"
              :placeholder="t('create.voice.search')"
              :aria-label="t('create.voice.search')"
              :aria-controls="listId"
              data-testid="voice-search"
              class="flex h-9 w-full min-w-0 rounded-button border border-transparent bg-field pr-3 pl-8 text-[12px] text-tx-dce6ec transition-colors duration-200 placeholder:text-muted hover:border-ov/15 focus-visible:border-accent focus-visible:outline-none"
            />
          </div>
          <div class="mt-2 flex gap-1" role="group" :aria-label="t('create.voice.filter')">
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
          <div :id="listId" ref="listEl" role="listbox" :aria-labelledby="`${listId}-label`" class="mt-2 max-h-72 overflow-y-auto">
            <div
              v-for="v in shown"
              :key="v.id"
              :class="['flex items-center gap-1 rounded-button pr-1 transition-colors hover:bg-ov/[0.05]', v.id === selected && 'bg-ov/[0.04]']"
            >
              <button
                type="button"
                role="option"
                :aria-selected="v.id === selected"
                :data-testid="`voice-${v.id}`"
                class="flex min-w-0 flex-1 items-center gap-2.5 rounded-button px-2.5 py-2 text-left focus-visible:bg-ov/[0.05] focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-accent"
                @click="choose(v.id)"
              >
                <span class="flex min-w-0 flex-1 flex-col">
                  <span class="truncate text-[12.5px] font-semibold text-tx-eef4f7">{{ v.id }}</span>
                  <span class="truncate text-[11px] text-tx-9aabb4">{{ genderLabel(v.gender) }} · {{ styleLabel(v.style) }}</span>
                </span>
                <Check class="size-4 shrink-0 text-accent" :class="v.id === selected ? 'opacity-100' : 'opacity-0'" aria-hidden="true" />
              </button>
              <VoicePlayButton
                :state="playState(v.id)"
                :progress="playing === v.id ? progress : 0"
                :aria-label="t(playing === v.id ? 'create.voice.stop' : 'create.voice.play', { voice: v.id })"
                :title="failed === v.id ? t('create.voice.sampleFailed') : t('create.voice.play', { voice: v.id })"
                :data-testid="`voice-play-${v.id}`"
                @click="toggle(v.id)"
              />
            </div>
            <p v-if="!shown.length" class="px-3 py-5 text-center text-[12px] text-muted" data-testid="voice-none">{{ t('create.voice.noneFound') }}</p>
          </div>
        </PopoverContent>
      </Popover>

      <VoicePlayButton
        v-if="current"
        size="md"
        :state="playState(current.id)"
        :progress="playing === current.id ? progress : 0"
        :aria-label="t(playing === current.id ? 'create.voice.stop' : 'create.voice.play', { voice: current.id })"
        :title="failed === current.id ? t('create.voice.sampleFailed') : t('create.voice.play', { voice: current.id })"
        data-testid="voice-play-selected"
        @click="toggle(current.id)"
      />
    </div>
    <p v-if="failed" role="alert" class="text-[12px] text-tx-e8a2a2">{{ t('create.voice.sampleFailed') }}</p>
  </section>
</template>
