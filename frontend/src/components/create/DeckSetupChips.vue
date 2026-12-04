<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { computed } from 'vue'
import { Languages, LayoutGrid, Palette } from 'lucide-vue-next'
import type { Presentation } from '@/api/types'
import type { CreateOptions } from './options'
import { lengthSummary, styleSummary } from './setupSummary'
const { t } = useI18n()

/**
 * The settings chips of a created deck, read-only: they were fixed when the deck was created. The language is the deck's
 * one language (slides, notes and voice), chosen on step 1 and shown only here; only the presenter can still change, on
 * the Presenter step. `language` names it when the deck doesn't (decks made before it was kept: the narration's).
 * `imported` decks keep their PowerPoint's slides, so only the language applies to them.
 */
const props = defineProps<{ presentation: Presentation; language?: string; imported?: boolean }>()

const shownLanguage = computed(() => props.presentation.language?.trim() || props.language?.trim() || '')

const style = computed(() => {
  const p = props.presentation
  return styleSummary((p.tone || 'default') as CreateOptions['tone'], (p.verbosity || 'standard') as CreateOptions['verbosity'])
})
const fixed = 'inline-flex h-9 max-w-full min-w-0 items-center gap-2 rounded-full border border-ov/[0.05] px-3 text-[12px] text-tx-a2b1b9'
</script>

<template>
  <div class="flex flex-wrap gap-2" role="group" :aria-label="t('create.chips.deckSettings')" data-testid="setup-chips">
    <span v-if="shownLanguage" :class="fixed" data-testid="chip-language-fixed"><Languages class="size-3.5 flex-none" aria-hidden="true" /><span class="truncate">{{ shownLanguage }}</span></span>
    <span v-if="!imported" :class="fixed" data-testid="chip-length-fixed"><LayoutGrid class="size-3.5 flex-none" aria-hidden="true" /><span class="truncate">{{ lengthSummary(String(presentation.n_slides ?? '')) }}</span></span>
    <span v-if="!imported" :class="fixed" data-testid="chip-style-fixed"><Palette class="size-3.5 flex-none" aria-hidden="true" /><span class="truncate">{{ style }}</span></span>
  </div>
</template>
