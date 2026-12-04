<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { ref } from 'vue'
import { Languages } from 'lucide-vue-next'
import LanguagePicker from './LanguagePicker.vue'
import SetupChip from './SetupChip.vue'
import type { CreateOptions } from './options'
import type { NarrationLanguage } from '@/lib/languages'
const { t } = useI18n()

/** The deck's one language (slides, notes and voice), as a chip under the topic. The other settings are under Advanced options. */
const props = defineProps<{ disabled?: boolean; voices?: readonly NarrationLanguage[] | null }>()
const options = defineModel<CreateOptions>('options', { required: true })

const languageOpen = ref(false)
</script>

<template>
  <div class="flex flex-wrap gap-2" role="group" :aria-label="t('create.chips.deckSettings')" data-testid="setup-chips">
    <SetupChip v-model:open="languageOpen" :label="t('create.chips.language')" :value="options.language" :icon="Languages" :description="t('create.chips.languageHint')" :disabled="disabled" testid="chip-language">
      <LanguagePicker v-model="options.language" :disabled="props.disabled" :voices="props.voices" bare />
    </SetupChip>
  </div>
</template>
