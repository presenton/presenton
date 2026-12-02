<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ArrowRight, FileStack, FileText, LayoutTemplate, Sparkles } from 'lucide-vue-next'
import PageHeader from '@/components/shell/PageHeader.vue'
import BrandLogo from '@/components/shell/BrandLogo.vue'
import DotBackground from '@/components/fx/DotBackground.vue'
import { Button } from '@/components/ui/button'
import PowerPointStart from './PowerPointStart.vue'
import type { PowerPointStart as Start } from '@/composables/usePowerPointStart'
import { rovingKeydown, rovingTab } from '@/lib/roving'

/**
 * The page before the wizard. It opens on the upload, because most decks start from an existing one; once the
 * PowerPoint is read, the user picks what to keep from it. Starting from a topic is the secondary link.
 */
type Mode = 'content' | 'template' | 'both'
const props = defineProps<{ start: Start; initial?: Mode | null }>()
const emit = defineEmits<{ choose: [mode: 'topic' | Mode] }>()
const { t } = useI18n()

const heading = ref<HTMLElement | null>(null)
// Coming from the wizard's Back the focused button is gone: land on the heading, as the wizard does per step.
onMounted(() => heading.value?.focus({ preventScroll: true }))

const ready = computed(() => props.start.phase.value === 'ready' && props.start.preview.value !== null)
const MODES = [
  { key: 'content', icon: FileText },
  { key: 'template', icon: LayoutTemplate },
  { key: 'both', icon: FileStack },
] as const
const picked = ref<Mode>(props.initial ?? 'content')
const pickedIndex = computed(() => MODES.findIndex((m) => m.key === picked.value))
</script>

<template>
  <PageHeader :title="t('views.new.title')" />
  <section class="workspace-card relative isolate">
    <DotBackground data-testid="start-field" class="opacity-10" />
    <div class="mx-auto flex min-h-full w-full max-w-[880px] flex-col gap-6" data-testid="start-chooser">
      <header>
        <BrandLogo class="mb-5 h-6 w-auto" />
        <h2 ref="heading" tabindex="-1" class="outline-none text-[22px] leading-[1.22] font-medium tracking-[-0.03em] text-balance text-tx-e4ecf0 max-[760px]:text-[19px]">
          {{ t('create.start.chooser.heading') }}
        </h2>
        <p class="mt-[9px] max-w-[60ch] text-[12px] leading-[1.7] text-tx-9aabb4">{{ t('create.start.chooser.lede') }}</p>
      </header>

      <PowerPointStart :start="start" variant="start" />

      <template v-if="ready">
        <div role="radiogroup" :aria-label="t('create.start.chooser.modesLabel')" class="grid grid-cols-3 gap-3 max-[900px]:grid-cols-1" @keydown="rovingKeydown">
          <button
            v-for="(m, i) in MODES"
            :key="m.key"
            type="button"
            role="radio"
            :aria-checked="picked === m.key"
            :tabindex="rovingTab(i, pickedIndex)"
            :data-testid="`start-mode-${m.key}`"
            class="flex min-w-0 gap-3 rounded-card border border-ov/[0.07] bg-[color-mix(in_oklab,var(--workspace-bg)_86%,transparent)] p-4 text-left backdrop-blur-[3px] transition-[border-color,background] duration-200 hover:border-lx-bee3f366 aria-checked:border-accent aria-checked:bg-sx-bee3f30d focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
            @click="picked = m.key"
          >
            <span class="grid size-10 flex-none place-items-center rounded-full bg-sx-bee3f31f text-accent">
              <component :is="m.icon" class="size-[18px]" aria-hidden="true" />
            </span>
            <span class="flex min-w-0 flex-col gap-1">
              <span class="text-[14px] font-semibold text-tx-eef4f7">{{ t(`create.start.chooser.${m.key}.title`) }}</span>
              <span class="text-[12px] leading-[1.6] text-tx-9aabb4">{{ t(`create.start.chooser.${m.key}.summary`) }}</span>
            </span>
          </button>
        </div>
        <Button type="button" data-testid="start-continue" class="h-[43px] min-w-[210px] self-end px-4 text-[12px] max-[559px]:h-11 max-[559px]:self-stretch" @click="emit('choose', picked)">
          {{ t('create.start.chooser.continue') }}
          <ArrowRight class="size-4" aria-hidden="true" />
        </Button>
      </template>

      <button
        type="button"
        data-testid="start-choose-topic"
        class="inline-flex items-center gap-2 self-center text-[12px] font-semibold text-accent underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent max-[559px]:min-h-11"
        @click="emit('choose', 'topic')"
      >
        <Sparkles class="size-4" aria-hidden="true" />
        {{ t('create.start.chooser.topicLink') }}
      </button>
    </div>
  </section>
</template>
