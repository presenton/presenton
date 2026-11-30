<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink } from 'vue-router'
import type { PresentationSummary } from '@/api/presentations'
import { useDeckVideoSrcs } from '@/api/videos'
import { hasVideoPlaceholder } from '@/components/editor/inspector/video/avatar-state'
import SlideView from '@/render/SlideView.vue'
import DeckActions from './DeckActions.vue'
import { coverSlide, deckEditPath, deckMeta, deckOpenPath, deckTitle } from './deckMeta'

const props = defineProps<{ presentation: PresentationSummary }>()
defineEmits<{ duplicate: []; delete: [] }>()

const { t } = useI18n()
const title = computed(() => deckTitle(props.presentation))
const cover = computed(() => coverSlide(props.presentation))
// Only a cover with an avatar slot fetches the deck's videos, to show its avatar instead of the placeholder.
const videoSrcFor = useDeckVideoSrcs(
  () => props.presentation.id,
  () => Boolean(cover.value && hasVideoPlaceholder(cover.value)),
)
</script>

<template>
  <article data-testid="deck" class="group min-w-0">
    <RouterLink
      :to="deckOpenPath(presentation)"
      :aria-label="t('library.deck.open', { title })"
      class="block aspect-video overflow-hidden rounded-card bg-sx-101416 shadow-[0_6px_15px_var(--shade-22)] transition-transform duration-200 motion-safe:group-hover:-translate-y-1"
    >
      <SlideView v-if="cover" :slide="cover" :theme="presentation.theme" :fonts="presentation.fonts" :video-src="videoSrcFor(cover.id)" fit="width" lazy />
    </RouterLink>
    <div class="mt-4 grid grid-cols-[1fr_auto] items-center gap-2">
      <div class="min-w-0">
        <h3 class="truncate text-[12px] font-medium text-tx-dbe7ef">{{ title }}</h3>
        <p class="mt-[7px] text-[10px] text-tx-95aab7">{{ deckMeta(presentation) }}</p>
      </div>
      <DeckActions :title="title" :edit-to="deckEditPath(presentation)" @duplicate="$emit('duplicate')" @delete="$emit('delete')" />
    </div>
  </article>
</template>
