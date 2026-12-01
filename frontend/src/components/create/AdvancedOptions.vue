<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { ChevronDown } from 'lucide-vue-next'
import GenerationOptions from './GenerationOptions.vue'
import type { CreateOptions } from './options'
const { t } = useI18n()

/** The optional settings of a new deck, closed on every visit so the Topic step stays short. */
defineProps<{ disabled?: boolean; hasPhoto: boolean }>()
const options = defineModel<CreateOptions>({ required: true })
</script>

<template>
  <details class="group border-t border-ov/[0.06] pt-5" data-testid="advanced-options">
    <summary
      class="flex cursor-pointer list-none items-center gap-2 rounded-button text-[13px] font-medium text-tx-e4ecf0 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent max-[559px]:min-h-11 [&::-webkit-details-marker]:hidden"
    >
      <ChevronDown class="size-4 -rotate-90 text-tx-8e9ca4 transition-transform duration-150 group-open:rotate-0" aria-hidden="true" />
      {{ t('create.advanced') }}
    </summary>
    <div class="pt-5">
      <GenerationOptions v-model="options" :has-photo="hasPhoto" :disabled="disabled" :sections="['images', 'style', 'extras', 'instructions']" bare />
    </div>
  </details>
</template>
