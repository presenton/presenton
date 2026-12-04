<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { computed } from 'vue'
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Check, UserRound } from 'lucide-vue-next'
import { deckVoiceKey, getDeckVoice, setDeckVoice } from '@/api/tts'
import VoicePicker from '@/components/create/VoicePicker.vue'
import { injectDeckNarration } from '@/components/editor/inspector/narration/useDeckNarration'
import PortraitHero from '@/components/editor/inspector/video/PortraitHero.vue'
import { injectDeckAvatars } from '@/components/editor/inspector/video/useDeckAvatars'
const { t } = useI18n()

/**
 * Step 2 (Presenter) of a created deck: the narration voice and the presenter photo, editable. The language is not here:
 * it was chosen once on the Topic step (and is shown in its summary), and the slides, notes and voice all use it.
 * Generation (Narration step, step 5) only reads these. Without presenter slides the deck is narrated by voice only, and
 * says so. Locked while a narration run is going, because it uses both.
 */
const props = defineProps<{ deckId: string; running: boolean; avatarWork: boolean }>()

const narration = injectDeckNarration()
const avatars = injectDeckAvatars()
const { videos, portraitMut } = avatars
const portraitOk = computed(() => Boolean(videos.value?.portrait))
const running = computed(() => props.running)
const avatarWork = computed(() => props.avatarWork)

// The narration voice, as picked on the new-deck Presenter step. Fixed once narration is recorded: a new voice would
// leave the recorded slides looking current to the Narration step, read by the old one.
const qc = useQueryClient()
const deckVoice = useQuery({ queryKey: () => deckVoiceKey(props.deckId), queryFn: () => getDeckVoice(props.deckId) })
const saveVoice = useMutation({
  mutationFn: (voice: string) => setDeckVoice(props.deckId, voice || null),
  onSuccess: (data) => qc.setQueryData(deckVoiceKey(props.deckId), data),
})
const recorded = computed(() => (narration.tts.value?.audios?.length ?? 0) > 0)
const voice = computed({
  get: () => saveVoice.variables.value ?? deckVoice.data.value?.voice ?? '',
  set: (v: string) => saveVoice.mutate(v),
})
</script>

<template>
    <div class="flex w-full flex-col gap-3" data-testid="avatar-setup">
      <section v-if="deckVoice.isSuccess.value" class="rounded-card border border-ov/[0.06] bg-ov/[0.015] px-4 py-3" data-testid="setup-voice">
        <VoicePicker v-model="voice" :disabled="running || recorded || saveVoice.isPending.value" />
        <p v-if="recorded" role="note" class="mt-2 text-[12px] text-muted" data-testid="setup-voice-locked">{{ t('create.voice.locked') }}</p>
        <p v-if="saveVoice.isError.value" role="alert" class="mt-2 text-[12px] text-tx-e8a2a2">{{ t('create.voice.saveFailed') }}</p>
      </section>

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
