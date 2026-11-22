<script setup>
import { useToastStore } from '../stores/toast'
import Icon from './Icon.vue'

const toast = useToastStore()

const iconFor = (type) => ({ success: 'check', error: 'warning', info: 'info' })[type] || 'info'
</script>

<template>
  <div class="toast-host" aria-live="polite" aria-atomic="false">
    <TransitionGroup name="toast">
      <div
        v-for="item in toast.items"
        :key="item.id"
        class="toast"
        :class="`toast--${item.type}`"
        role="status"
      >
        <span class="toast__icon"><Icon :name="iconFor(item.type)" :size="18" :stroke-width="2.4" /></span>
        <p>{{ $t(item.message) }}</p>
        <button class="toast__close" type="button" :aria-label="$t('Dismiss')" @click="toast.remove(item.id)">
          <Icon name="close" :size="16" />
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toast-host {
  position: fixed;
  right: 20px;
  bottom: 20px;
  z-index: 150;
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: min(380px, calc(100vw - 32px));
  pointer-events: none;
}

.toast {
  pointer-events: auto;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 13px 14px;
  background: var(--paper);
  border: 2.5px solid var(--ink);
  border-radius: 14px;
  box-shadow: 4px 4px 0 var(--ink);
  font-size: 0.92rem;
  line-height: 1.35;
}

.toast p {
  margin: 0;
  flex: 1;
  font-weight: 600;
}

.toast__icon {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border: 2px solid var(--ink);
  border-radius: 50%;
  background: var(--yellow);
  flex: none;
}

.toast--success .toast__icon {
  background: var(--green);
}

.toast--error .toast__icon {
  background: var(--pink);
  color: white;
}

.toast__close {
  border: none;
  background: transparent;
  padding: 2px;
  cursor: pointer;
  color: var(--ink);
  opacity: 0.65;
}

.toast__close:hover {
  opacity: 1;
}

.toast-enter-active,
.toast-leave-active {
  transition: transform 0.25s ease, opacity 0.25s ease;
}

.toast-enter-from,
.toast-leave-to {
  transform: translateY(12px) rotate(-1deg);
  opacity: 0;
}

@media (max-width: 640px) {
  .toast-host {
    right: 12px;
    left: 12px;
    bottom: 12px;
    max-width: none;
  }
}
</style>
