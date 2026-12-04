<script setup lang="ts">
import { computed } from 'vue'
import { Pause, Play } from 'lucide-vue-next'

/**
 * A round play button for a voice sample. Its border is a ring that fills clockwise from the top as the sample plays;
 * while the sample loads, a short arc spins around it.
 */
const props = withDefaults(
  defineProps<{ state: 'idle' | 'loading' | 'playing' | 'failed'; progress?: number; size?: 'sm' | 'md' }>(),
  { progress: 0, size: 'sm' },
)

// The ring lives in a 36×36 viewBox: radius 16.5 leaves room for the 1.5 stroke.
const R = 16.5
const C = 2 * Math.PI * R
const offset = computed(() => C * (1 - Math.min(1, Math.max(0, props.progress))))
</script>

<template>
  <button
    type="button"
    :data-state="state"
    :class="[
      'group relative grid flex-none place-items-center rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-40',
      size === 'md' ? 'size-10' : 'size-8',
      state === 'failed' ? 'text-tx-e8a2a2' : 'text-accent hover:bg-sx-bee3f31a',
    ]"
  >
    <svg viewBox="0 0 36 36" class="pointer-events-none absolute inset-0 size-full -rotate-90" aria-hidden="true">
      <circle cx="18" cy="18" :r="R" fill="none" stroke="currentColor" stroke-width="1.5" class="opacity-25" />
      <circle
        v-if="state === 'playing'"
        cx="18"
        cy="18"
        :r="R"
        fill="none"
        stroke="currentColor"
        stroke-width="1.5"
        stroke-linecap="round"
        :stroke-dasharray="C"
        :stroke-dashoffset="offset"
        data-testid="voice-progress"
      />
      <circle
        v-else-if="state === 'loading'"
        cx="18"
        cy="18"
        :r="R"
        fill="none"
        stroke="currentColor"
        stroke-width="1.5"
        stroke-linecap="round"
        :stroke-dasharray="`${C * 0.25} ${C}`"
        class="origin-center animate-spin"
      />
    </svg>
    <Pause v-if="state === 'playing'" :class="size === 'md' ? 'size-4' : 'size-3.5'" fill="currentColor" aria-hidden="true" />
    <Play v-else :class="[size === 'md' ? 'size-4' : 'size-3.5', 'translate-x-px']" fill="currentColor" aria-hidden="true" />
  </button>
</template>
