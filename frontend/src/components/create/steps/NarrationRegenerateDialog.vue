<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
const { t } = useI18n()

/** Confirms redoing the whole narration: saved notes, voice clips and presenter videos are replaced. */
const props = defineProps<{ slides: number; videos: number }>()
const open = defineModel<boolean>('open', { default: false })
const emit = defineEmits<{ confirm: [] }>()

function confirm() {
  open.value = false
  emit('confirm')
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent data-testid="narration-regenerate-dialog">
      <DialogHeader>
        <DialogTitle>{{ t('create.narration.regenerate.title') }}</DialogTitle>
        <DialogDescription>
          {{ t('create.narration.regenerate.description', { count: props.slides }, props.slides) }}
          <template v-if="props.videos > 0">
            {{ ' ' }}{{ t('create.narration.regenerate.videos', { count: props.videos }, props.videos) }}
          </template>
        </DialogDescription>
      </DialogHeader>
      <DialogFooter>
        <Button variant="outline" @click="open = false">{{ t('common.actions.cancel') }}</Button>
        <Button variant="destructive" data-testid="narration-regenerate-confirm" @click="confirm">{{ t('create.narration.regenerate.confirm') }}</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
