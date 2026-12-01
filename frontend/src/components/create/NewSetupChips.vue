<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { nextTick, ref } from 'vue'
import { Languages } from 'lucide-vue-next'
import LanguagePicker from './LanguagePicker.vue'
import SetupChip from './SetupChip.vue'
import type { CreateOptions } from './options'
const { t } = useI18n()

/** The slide language, as a chip under the topic. The other settings are under Advanced options. */
const props = defineProps<{ disabled?: boolean }>()
const options = defineModel<CreateOptions>('options', { required: true })

const languageOpen = ref(false)
/** Opens the Language chip and puts the cursor in its select (documents need a language). */
async function openLanguage() {
  languageOpen.value = true
  await nextTick()
  await nextTick()
  document.getElementById('opt-language')?.focus()
}
defineExpose({ openLanguage })
</script>

<template>
  <div class="flex flex-wrap gap-2" role="group" :aria-label="t('create.chips.deckSettings')" data-testid="setup-chips">
    <SetupChip v-model:open="languageOpen" :label="t('create.chips.language')" :value="options.language" :icon="Languages" :description="t('create.chips.languageHint')" :disabled="disabled" testid="chip-language">
      <LanguagePicker v-model="options.language" :disabled="props.disabled" bare />
    </SetupChip>
  </div>
</template>
