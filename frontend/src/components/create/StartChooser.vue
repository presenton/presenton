<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ArrowRight, Check, FileUp, Sparkles } from 'lucide-vue-next'
import PageHeader from '@/components/shell/PageHeader.vue'
import BrandLogo from '@/components/shell/BrandLogo.vue'
import DotBackground from '@/components/fx/DotBackground.vue'

/**
 * The page before the wizard: start from a topic (the AI writes the deck on a template) or from a PowerPoint (its
 * slides and design are kept). Each card says what that path does; picking one opens its steps.
 */
const emit = defineEmits<{ choose: [mode: 'topic' | 'pptx'] }>()
const { t, tm, rt } = useI18n()

const heading = ref<HTMLElement | null>(null)
// Coming from the wizard's Back the focused button is gone: land on the heading, as the wizard does per step.
onMounted(() => heading.value?.focus({ preventScroll: true }))

const list = (key: string) => (tm(key) as unknown[]).map((m) => rt(m as Parameters<typeof rt>[0]))
const cards = computed(() =>
  (['topic', 'pptx'] as const).map((key) => ({
    key,
    icon: key === 'topic' ? Sparkles : FileUp,
    title: t(key === 'topic' ? 'create.start.fromTopic' : 'create.start.fromPowerPoint'),
    summary: t(`create.start.chooser.${key}.summary`),
    points: list(`create.start.chooser.${key}.points`),
    cta: t(`create.start.chooser.${key}.cta`),
  })),
)
</script>

<template>
  <PageHeader :title="t('views.new.title')" />
  <section class="workspace-card relative isolate">
    <DotBackground data-testid="start-field" class="opacity-10" />
    <div class="mx-auto flex min-h-full w-full max-w-[880px] flex-col gap-6">
      <header>
        <BrandLogo class="mb-5 h-6 w-auto" />
        <h2 ref="heading" tabindex="-1" class="outline-none text-[22px] leading-[1.22] font-medium tracking-[-0.03em] text-balance text-tx-e4ecf0 max-[760px]:text-[19px]">
          {{ t('create.start.chooser.heading') }}
        </h2>
        <p class="mt-[9px] max-w-[60ch] text-[12px] leading-[1.7] text-tx-9aabb4">{{ t('create.start.chooser.lede') }}</p>
      </header>

      <div class="grid grid-cols-2 gap-3 max-[760px]:grid-cols-1" data-testid="start-chooser">
        <div
          v-for="c in cards"
          :key="c.key"
          class="group relative flex min-w-0 flex-col gap-4 rounded-card border border-ov/[0.07] bg-[color-mix(in_oklab,var(--workspace-bg)_86%,transparent)] p-5 backdrop-blur-[3px] transition-[border-color,background,box-shadow,translate] duration-200 hover:-translate-y-px hover:border-accent hover:bg-sx-bee3f30d hover:shadow-[0_8px_24px_var(--shade-4d)] has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-accent"
        >
          <span class="grid size-10 place-items-center rounded-full bg-sx-bee3f31f text-accent">
            <component :is="c.icon" class="size-[18px]" aria-hidden="true" />
          </span>
          <div class="flex flex-col gap-1.5">
            <h3 :id="`start-${c.key}-title`" class="text-[15px] font-semibold text-tx-eef4f7">{{ c.title }}</h3>
            <p :id="`start-${c.key}-summary`" class="text-[12px] leading-[1.6] text-tx-9aabb4">{{ c.summary }}</p>
          </div>
          <ul class="flex flex-col gap-2">
            <li v-for="p in c.points" :key="p" class="flex gap-2 text-[12px] leading-[1.5] text-tx-dbe7ef">
              <Check class="mt-[2px] size-3.5 flex-none text-accent" aria-hidden="true" />{{ p }}
            </li>
          </ul>
          <!-- The CTA is the real button; its hit area stretches over the whole card. -->
          <button
            type="button"
            :data-testid="`start-choose-${c.key}`"
            :aria-describedby="`start-${c.key}-summary`"
            class="mt-auto inline-flex items-center gap-1.5 border-t border-ov/[0.06] pt-4 text-left text-[12px] font-semibold text-accent outline-none after:absolute after:inset-0 after:rounded-card"
            @click="emit('choose', c.key)"
          >
            {{ c.cta }}
            <ArrowRight class="size-4 transition-transform duration-200 group-hover:translate-x-0.5" aria-hidden="true" />
          </button>
        </div>
      </div>
    </div>
  </section>
</template>
