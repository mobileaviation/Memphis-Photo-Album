<script setup>
import { ref, watch } from 'vue'
import api, { apiError } from '../api'
import BaseModal from './BaseModal.vue'
import CategoryThumbnailPicker from './CategoryThumbnailPicker.vue'
import { useToastStore } from '../stores/toast'

const props = defineProps({ open: Boolean, album: { type: Object, required: true } })
const emit = defineEmits(['close', 'saved'])
const toast = useToastStore()
const selected = ref([])
const saving = ref(false)

watch(() => props.open, open => {
  if (open) selected.value = props.album.thumbnail_photo_id ? [props.album.thumbnail_photo_id] : []
}, { immediate: true })

async function save() {
  if (saving.value) return
  saving.value = true
  try {
    const { data } = await api.patch(`/albums/${props.album.id}/cover`, {
      thumbnail_photo_id: selected.value[0] ?? null,
    })
    emit('saved', data)
    emit('close')
  } catch (error) {
    toast.error(apiError(error))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <BaseModal :open="open" title="Album thumbnail" :subtitle="album.name" @close="emit('close')">
    <CategoryThumbnailPicker v-if="open" :key="album.id" v-model="selected"
      :album-id="album.id" :max-selection="1" :disabled="saving" />
    <template #footer>
      <button type="button" class="btn btn--ghost" :disabled="saving" @click="emit('close')">{{ $t('Cancel') }}</button>
      <button type="button" class="btn btn--primary" :disabled="saving" @click="save">{{ $t('Save changes') }}</button>
    </template>
  </BaseModal>
</template>
