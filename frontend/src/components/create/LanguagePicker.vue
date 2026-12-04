<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Languages } from 'lucide-vue-next'
import { Label } from '@/components/ui/label'
import { LANGUAGES, matchNarrationLanguage, type NarrationLanguage } from '@/lib/languages'
const { t } = useI18n()

/**
 * The deck's one language, chosen here on the first create step and nowhere else: the slides, the speaker notes and
 * the voice all use it. `bare` drops the card and header: the Language chip's popover supplies its own title.
 * Only languages the voice speaks are offered; `voices` is the live narration language list and, once it is in, trims
 * the list further. A label from an older deck or draft the voice can't speak stays selectable, with a note.
 * `hint` overrides the header line (an imported PowerPoint keeps its slides, so there it is the voice's language).
 */
const props = defineProps<{ disabled?: boolean; bare?: boolean; voices?: readonly NarrationLanguage[] | null; hint?: string }>()
const model = defineModel<string>({ required: true })

const speaks = (label: string) => !props.voices?.length || matchNarrationLanguage(props.voices, label) !== ''
const options = computed(() => {
  // A label from an older draft or deck that the list no longer has stays selectable, so the select never shows blank.
  const spoken = LANGUAGES.filter(speaks)
  const list = spoken.includes(model.value) ? spoken : [model.value, ...spoken]
  return list.map((l) => ({ value: l, label: speaks(l) ? l : `${l} — ${t('create.chips.slidesOnly')}` }))
})
const silent = computed(() => !speaks(model.value))
</script>

<template>
  <section :class="bare ? 'flex flex-col gap-6' : 'flex flex-col gap-6 rounded-card border border-ov/[0.07] bg-gradient-to-b from-ov/[0.03] to-ov/[0.01] p-5 shadow-[inset_0_1px_0_#ffffff0a] max-[520px]:p-4'">
    <header v-if="!bare" class="flex items-center gap-3">
      <span class="grid size-8 flex-none place-items-center rounded-full bg-sx-bee3f31a text-accent" aria-hidden="true"><Languages class="size-4" /></span>
      <span class="flex min-w-0 flex-col">
        <span class="text-[13px] font-semibold tracking-[-0.01em] text-tx-eef4f7">{{ t('create.chips.language') }}</span>
        <span class="text-[12px] text-tx-8e9ca4">{{ hint ?? t('create.chips.languageHint') }}</span>
      </span>
    </header>
    <div class="flex flex-col gap-2">
      <Label for="opt-language" class="sr-only">{{ t('create.chips.language') }}</Label>
      <select
        id="opt-language"
        class="h-10 w-full max-w-[340px] rounded-button border border-lx-bee3f355 bg-field px-3 text-[13px] text-tx-dce6ec hover:border-ov/15 focus-visible:border-accent disabled:opacity-40"
        :value="model"
        :disabled="disabled"
        :aria-describedby="silent ? 'opt-language-silent' : undefined"
        @change="model = ($event.target as HTMLSelectElement).value"
      >
        <option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option>
      </select>
      <p v-if="silent" id="opt-language-silent" role="note" data-testid="language-no-voice" class="max-w-[340px] text-[12px] text-tx-a9c4d2">
        {{ t('create.chips.noVoice', { language: model }) }}
      </p>
    </div>
  </section>
</template>
