<script setup>
import BaseModal from './BaseModal.vue'
import Icon from './Icon.vue'

defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, default: 'Are you sure?' },
  message: { type: String, default: '' },
  confirmLabel: { type: String, default: 'Delete' },
  cancelLabel: { type: String, default: 'Cancel' },
  danger: { type: Boolean, default: true },
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(['confirm', 'close'])
</script>

<template>
  <BaseModal
    :open="open"
    :title="title"
    size="sm"
    :close-on-backdrop="!busy"
    @close="!busy && emit('close')"
  >
    <div class="confirm">
      <span class="confirm__icon" :class="{ 'confirm__icon--danger': danger }">
        <Icon :name="danger ? 'trash' : 'info'" :size="24" />
      </span>
      <p>{{ $t(message) }}</p>
    </div>
    <template #footer>
      <button class="btn btn--ghost" type="button" :disabled="busy" @click="emit('close')">
        {{ $t(cancelLabel) }}
      </button>
      <button
        class="btn"
        :class="danger ? 'btn--danger' : 'btn--primary'"
        type="button"
        :disabled="busy"
        @click="emit('confirm')"
      >
        <span v-if="busy" class="spinner spinner--small"></span>
        <Icon v-else :name="danger ? 'trash' : 'check'" :size="18" />
        {{ $t(busy ? 'Working…' : confirmLabel) }}
      </button>
    </template>
  </BaseModal>
</template>

<style scoped>
.confirm {
  display: flex;
  gap: 14px;
  align-items: flex-start;
}

.confirm__icon {
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border: 2.5px solid var(--ink);
  border-radius: 14px;
  background: var(--yellow);
  flex: none;
}

.confirm__icon--danger {
  background: var(--pink-soft);
  color: var(--danger);
}

.confirm p {
  margin: 0;
  padding-top: 3px;
  color: var(--ink);
  line-height: 1.5;
}
</style>
