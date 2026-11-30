<script setup lang="ts">
import { computed } from 'vue'
import DotGrid from '@/components/fx/DotGrid.vue'
import { useTheme } from '@/composables/useTheme'

/**
 * The shared page background (start choice, login, setup): a grid of quiet dots that the cursor pushes and lights up
 * with the accent, colours per theme so the page reads first. The parent needs `relative isolate`.
 */
const { resolved } = useTheme()
const dots = computed(() =>
  resolved.value === 'light' ? { base: '#c4d9e5', active: '#176f99' } : { base: '#353f44', active: '#bee3f3' },
)
</script>

<template>
  <DotGrid
    class-name="pointer-events-none !absolute inset-0 -z-10"
    :base-color="dots.base"
    :active-color="dots.active"
    :dot-size="3"
    :gap="22"
    :proximity="140"
    :fade="0.5"
    :glow="0.4"
    :click-shock="false"
    aria-hidden="true"
  />
</template>
