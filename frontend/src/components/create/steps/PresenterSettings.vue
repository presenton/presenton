<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { computed } from 'vue'
import { Check, Languages, TriangleAlert, UserRound } from 'lucide-vue-next'
import { injectDeckNarration } from '@/components/editor/inspector/narration/useDeckNarration'
import PortraitHero from '@/components/editor/inspector/video/PortraitHero.vue'
import { injectDeckAvatars } from '@/components/editor/inspector/video/useDeckAvatars'
const { t } = useI18n()

/**
 * Step 2 (Presenter) of a created deck: the presenter photo, editable, and the deck's language, read only. The language
 * was chosen once on the Topic step and the slides, notes and voice all use it, so it is not chosen again here. Generation
 * (Narration step, step 5) only reads them. Without presenter slides the deck is narrated by voice only, and says so. Locked while a narration run is going, because it uses both.
 */
const props = defineProps<{ running: boolean; languageOk: boolean; avatarWork: boolean; deckLanguage?: string | null }>()

const narration = injectDeckNarration()
const avatars = injectDeckAvatars()
const { languageName, languageUnsupported } = narration
const { videos, portraitMut } = avatars
const portraitOk = computed(() => Boolean(videos.value?.portrait))
const running = computed(() => props.running)
const languageOk = computed(() => props.languageOk)
/** The deck's language as chosen on step 1; the narration language's name for older decks without one. */
const shownLanguage = computed(() => props.deckLanguage?.trim() || languageName.value)
const avatarWork = computed(() => props.avatarWork)
</script>

<template>
    <div class="flex w-full flex-col gap-3" data-testid="avatar-setup">
      <!-- Language: one full-width row -->
      <section
        class="flex items-center gap-3 rounded-card border border-ov/[0.06] bg-ov/[0.015] px-4 py-3 max-[560px]:flex-col max-[560px]:items-stretch"
        data-testid="setup-language"
        :data-ok="String(languageOk)"
      >
        <div class="flex min-w-0 flex-1 items-center gap-2.5">
          <span class="grid size-8 flex-none place-items-center rounded-full bg-accent/10 text-accent"><Languages class="size-4" aria-hidden="true" /></span>
          <div class="flex min-w-0 flex-col">
            <h3 class="text-[13px] font-semibold text-tx-f6f8f9">{{ t('create.chips.language') }}</h3>
            <span class="text-[12px] text-muted">{{ t('create.presenterStep.languageHint') }}</span>
          </div>
        </div>
        <div class="flex min-w-0 flex-none items-center gap-2 max-[560px]:w-full" data-testid="setup-language-value">
          <span class="truncate text-[13px] font-medium text-tx-f6f8f9">{{ shownLanguage }}</span>
          <Check v-if="languageOk" class="size-4 flex-none text-accent" role="img" :aria-label="t('create.done')" />
        </div>
      </section>
      <p
        v-if="languageUnsupported"
        role="note"
        class="-mt-1 flex items-start gap-2 px-1 text-[12px] text-tx-a9c4d2"
        data-testid="setup-language-unsupported"
      >
        <TriangleAlert class="mt-px size-3.5 flex-none" aria-hidden="true" />{{ t('create.presenterStep.languageUnsupported', { language: shownLanguage }) }}
      </p>

      <p v-if="!avatarWork" class="rounded-card border border-ov/[0.06] bg-ov/[0.015] px-4 py-3 text-[12px] text-muted" data-testid="setup-voice-only">
        {{ t('create.presenterStep.voiceOnlyReason') }}
      </p>

      <!-- Presenter: the big card -->
      <section
        v-if="avatarWork"
        class="flex flex-col gap-4 rounded-card border border-ov/[0.06] bg-ov/[0.015] p-5"
        data-testid="setup-portrait"
        :data-ok="String(portraitOk)"
      >
        <div class="flex items-center gap-2.5">
          <span class="grid size-8 flex-none place-items-center rounded-full bg-accent/10 text-accent"><UserRound class="size-4" aria-hidden="true" /></span>
          <div class="flex flex-col">
            <h3 class="text-[13px] font-semibold text-tx-f6f8f9">{{ t('create.presenter.title') }}</h3>
            <span class="text-[12px] text-muted">{{ portraitOk ? t('create.presenterStep.yourPresenter') : t('create.presenterStep.addPhoto') }}</span>
          </div>
          <Check v-if="portraitOk" class="ml-auto size-4 text-accent" role="img" :aria-label="t('create.done')" />
        </div>
        <PortraitHero
          class="mx-auto w-full max-w-[380px]"
          :portrait="videos?.portrait"
          :busy="running || portraitMut.isPending.value"
          @upload="portraitMut.mutate($event)"
          @remove="portraitMut.mutate(null)"
        />
      </section>
    </div>
</template>
